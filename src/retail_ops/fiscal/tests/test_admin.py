from datetime import date, timedelta

import pytest

from retail_ops.core.db import session_scope
from retail_ops.core.errors import ValidationError
from retail_ops.fiscal.api import router
from retail_ops.fiscal.schemas import ProfileRequest
from retail_ops.fiscal.service import FiscalService

DEVICES = "/api/v1/fiscal/devices"
STANDARD = {
    "tax_treatment": "standard", "tax_type": "T1", "tax_subtype": "V009", "item_code": "EG-1"
}


def test_devices(client, admin_headers, seeded):
    body = {"location_id": seeded["branch_id"], "serial_number": "POS-1", "os_version": "os"}
    device = client.post(DEVICES, json=body, headers=admin_headers)
    assert device.status_code == 201
    assert client.post(DEVICES, json=body, headers=admin_headers).status_code == 409
    warehouse = {**body, "location_id": seeded["warehouse_id"], "serial_number": "POS-2"}
    assert client.post(DEVICES, json=warehouse, headers=admin_headers).status_code == 422
    path = f"{DEVICES}/{device.json()['id']}"
    retired = client.patch(path, json={"status": "retired"}, headers=admin_headers)
    assert retired.json()["status"] == "retired"
    assert client.get(DEVICES, headers=admin_headers).json() == [retired.json()]


def test_profile_is_used_by_the_next_sale(client, admin_headers, seeded):
    path = f"/api/v1/fiscal/products/{seeded['product_id']}"
    reduced = {**STANDARD, "tax_treatment": "reduced"}
    for body in (STANDARD, reduced):
        response = client.put(f"{path}/profile", json=body, headers=admin_headers)
        assert response.status_code == 200
    rows = client.get(f"{path}/profiles", headers=admin_headers).json()
    assert [row["tax_treatment"] for row in rows] == ["reduced"]

    stock = {
        "location_id": seeded["branch_id"], "product_id": seeded["product_id"],
        "quantity_delta": 5, "note": "count", "client_reference": "a1",
    }
    client.post("/api/v1/stock/adjustments", json=stock, headers=admin_headers)
    shift = client.post(
        "/api/v1/pos/shifts", json={"location_id": seeded["branch_id"]}, headers=admin_headers
    ).json()["id"]
    sale = {
        "shift_id": shift,
        "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
        "payments": [{"method": "cash", "amount_minor": 500}],
    }
    line = client.post("/api/v1/pos/sales", json=sale, headers=admin_headers).json()["lines"][0]
    assert (line["net_minor"], line["tax_minor"], line["rate_bp"]) == (476, 24, 500)


@pytest.mark.parametrize(
    "change",
    [
        {"tax_subtype": None},
        {"tax_type": None, "tax_subtype": None},
        {"tax_treatment": "table_percentage"},
        {"tax_treatment": "exempt", "rate_bp": 1400},
        {"tax_treatment": "table_fixed"},
    ],
)
def test_profiles_that_cannot_work(change):
    with pytest.raises(ValueError):
        ProfileRequest(**{**STANDARD, **change})


def test_profile_cannot_start_in_the_past(engine, seeded):
    past = ProfileRequest(**STANDARD, effective_from=date.today() - timedelta(days=3))
    with session_scope() as session, pytest.raises(ValidationError):
        FiscalService(session).set_profile(seeded["product_id"], past.model_dump())


def test_only_admins(client, operator_headers, viewer_headers):
    for headers in (operator_headers, viewer_headers):
        for route in router.routes:
            for method in route.methods:
                path = route.path.replace("{device_id}", "1").replace("{product_id}", "1")
                assert client.request(method, path, headers=headers).status_code == 403
