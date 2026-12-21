import pytest
from pydantic import TypeAdapter

from conftest import ADMIN, requires_postgres
from retail_ops.core.body_limit import MAX_BODY_BYTES
from retail_ops.core.config import PUBLISHED_SECRETS, Settings
from retail_ops.core.text import Code


@pytest.mark.parametrize("secret", [*PUBLISHED_SECRETS, ""])
def test_published_or_empty_secret(secret):
    with pytest.raises(ValueError):
        Settings(environment="production", jwt_secret=secret)


def test_code_is_stored_in_upper_case():
    assert TypeAdapter(Code).validate_python(" sug-1 ") == "SUG-1"


def test_large_body_is_refused(client):
    def chunks():
        for _ in range(MAX_BODY_BYTES // 1024 + 1):
            yield b" " * 1024

    for content in (b" " * (MAX_BODY_BYTES + 1), chunks()):
        assert client.post("/api/v1/pos/sales", content=content).status_code == 413


def test_body_at_the_limit_is_read(client):
    response = client.post("/api/v1/pos/sales", content=b" " * MAX_BODY_BYTES)
    assert response.status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {"price_minor": None},
        {"name": None},
        {"is_active": None},
        {"sku": "  "},
        {"sku": "\u00df" * 64},
    ],
)
def test_product_update_rejects(client, admin_headers, seeded, body):
    path = f"/api/v1/products/{seeded['product_id']}"
    assert client.patch(path, json=body, headers=admin_headers).status_code == 422


def test_barcode_can_be_cleared(client, admin_headers, seeded):
    path = f"/api/v1/products/{seeded['product_id']}"
    client.patch(path, json={"barcode": "6221234567890"}, headers=admin_headers)
    response = client.patch(path, json={"barcode": None}, headers=admin_headers)
    assert response.json()["barcode"] is None


@pytest.mark.parametrize("day", ["0001-01-01", "9999-12-31"])
def test_report_date_range(client, admin_headers, day):
    response = client.get(f"/api/v1/reports/sales/daily?date={day}", headers=admin_headers)
    assert response.status_code == 422


def test_infinite_quantity(client, admin_headers, seeded):
    body = (
        f'{{"location_id": {seeded["branch_id"]}, "product_id": {seeded["product_id"]}, '
        '"client_reference": "a", "note": "count", "quantity": Infinity}'
    )
    headers = {**admin_headers, "Content-Type": "application/json"}
    response = client.post("/api/v1/stock/receipts", content=body, headers=headers)
    assert response.status_code == 422


@requires_postgres
def test_values_the_database_refuses(client, admin_headers):
    form = {"username": "a\x00b", "password": ADMIN[1]}
    assert client.post("/api/v1/auth/token", data=form).status_code == 422
    response = client.get(f"/api/v1/pos/sales/{2**70}", headers=admin_headers)
    assert response.status_code == 422


def test_password_with_a_lone_surrogate(client):
    boundary = "b"
    fields = {"username": "admin@example.com", "password": "+2AA-"}
    body = "".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
        for name, value in fields.items()
    )
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}; charset=utf-7"}
    response = client.post(
        "/api/v1/auth/token", content=f"{body}--{boundary}--\r\n", headers=headers
    )
    assert response.status_code == 401


@pytest.mark.parametrize("sent, kept", [("till-1.42", True), ("x" * 65, False), ("a b", False)])
def test_request_id(client, sent, kept):
    answer = client.get("/health/live", headers={"X-Request-ID": sent}).headers["x-request-id"]
    assert (answer == sent) is kept
