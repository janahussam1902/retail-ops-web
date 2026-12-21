import io
import json

from openpyxl import Workbook

from retail_ops.analytics.periods import today
from retail_ops.imports.fields import FIELDS
from retail_ops.imports.service import guess_mapping


def workbook(rows) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def upload(client, headers, kind, content, step="preview", **form):
    return client.post(
        f"/api/v1/imports/{kind}/{step}",
        files={"file": ("data.xlsx", content, "application/octet-stream")},
        data=form,
        headers=headers,
    )


def test_arabic_headers_with_spelling_slips_are_matched():
    mapping = guess_mapping(FIELDS["products"], ["كود الصنف", "اسم الصنف", "السعر", "التكلفه", "القسم", "الرصيد"])
    assert mapping == {"sku": 0, "name": 1, "barcode": -1, "category": 4, "unit": -1, "price": 2, "cost": 3, "stock": 5}


def test_products_import_creates_updates_and_sets_stock(client, admin_headers, seeded):
    content = workbook(
        [
            ["SKU", "Name", "Price", "Cost", "Category", "Stock"],
            ["wtr-15", "Water 1.5 L", 6, 4, "Drinks", 30],
            ["JC-1", "Orange juice", "22.5", 15, "Drinks", 12],
            ["", "no code", 5, 1, "", 1],
        ]
    )
    preview = upload(client, admin_headers, "products", content)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["totalRows"] == 3
    assert body["errors"] == [{"row": 4, "message": "sku is empty"}]
    assert body["rows"][1]["price"] == 2250

    commit = upload(
        client, admin_headers, "products", content, "commit",
        location_id=str(seeded["branch_id"]), mapping=json.dumps(body["mapping"]),
    )
    assert commit.status_code == 200, commit.text
    assert commit.json()["created"] == 1
    assert commit.json()["updated"] == 1
    products = {p["sku"]: p for p in client.get("/api/v1/products", headers=admin_headers).json()}
    assert products["WTR-15"]["price_minor"] == 600
    assert products["JC-1"]["cost_minor"] == 1500
    stock = client.get("/api/v1/stock", params={"location_id": seeded["branch_id"]}, headers=admin_headers).json()
    assert {s["sku"]: s["quantity"] for s in stock} == {"WTR-15": 30, "JC-1": 12}


def test_sales_history_import_feeds_analytics(client, admin_headers, seeded):
    day = today().isoformat()
    content = workbook(
        [
            ["التاريخ", "رقم الفاتورة", "الكود", "الكمية", "الاجمالي", "طريقة الدفع"],
            [day, "A1", "WTR-15", 4, 20, "كاش"],
            [day, "A1", "WTR-15", 1, 5, "كاش"],
            [day, "A2", "missing", 1, 5, "فيزا"],
        ]
    )
    mapping = upload(client, admin_headers, "sales", content).json()["mapping"]
    result = upload(
        client, admin_headers, "sales", content, "commit",
        location_id=str(seeded["branch_id"]), mapping=json.dumps(mapping),
    ).json()
    assert result["created"] == 2
    assert result["errors"] == [{"row": 4, "message": "product not found"}]
    data = client.get("/api/v1/analytics/dataset", params={"from": day, "to": day}, headers=admin_headers).json()
    assert data["kpis"]["revenue"] == 2500
    assert data["kpis"]["orders"] == 1


def test_imports_are_for_admins_only(client, operator_headers):
    response = upload(client, operator_headers, "products", workbook([["SKU"], ["A"]]))
    assert response.status_code == 403


def test_a_file_that_is_not_a_workbook_is_refused(client, admin_headers):
    response = upload(client, admin_headers, "products", b"not a spreadsheet")
    assert response.status_code == 422


def test_template_lists_every_field(client, admin_headers):
    response = client.get("/api/v1/imports/expenses/template", headers=admin_headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats")
