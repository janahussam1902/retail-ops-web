import pytest

from retail_ops.fiscal.document import build_receipt, receipt_uuid, serialize

SELLER = {
    "rin": "123456789",
    "companyTradeName": "MK Markets",
    "branchCode": "B1",
    "branchAddress": {
        "country": "EG",
        "governate": "Cairo",
        "regionCity": "Nasr City",
        "street": "Street",
        "buildingNumber": "1",
    },
    "deviceSerialNumber": "POS-1",
    "activityCode": "4711",
}


def receipt(previous_uuid=None, total=11.40, **header):
    item = {
        "internalCode": "SKU-1",
        "description": "Water",
        "itemType": "EGS",
        "itemCode": "EG-1",
        "unitType": "EA",
        "quantity": 1,
        "unitPrice": 10.00,
        "netSale": 10.00,
        "totalSale": 10.00,
        "total": 11.40,
        "taxableItems": [{"taxType": "T1", "subType": "V009", "amount": 1.40, "rate": 14.0}],
    }
    return build_receipt(
        kind=header.get("kind", "sale"),
        receipt_number="B1-000001",
        issued_at="2026-12-11T20:00:00Z",
        body={
            "seller": SELLER,
            "buyer": {"type": "P"},
            "itemData": [item],
            "totalSales": 10.00,
            "netAmount": 10.00,
            "totalAmount": total,
            "taxTotals": [{"taxType": "T1", "amount": 1.40}],
            "paymentMethod": "C",
        },
        previous_uuid=previous_uuid,
        reference_uuid=header.get("reference_uuid"),
    )


@pytest.mark.parametrize(
    "value, expected",
    [
        ({"rin": "1", "quantity": 7.0}, '"RIN""1""QUANTITY""7.0"'),
        ({"header": {"uuid": ""}}, '"HEADER""UUID"""'),
        (
            {"taxTotals": [{"taxType": "T1"}, {"taxType": "T4"}]},
            '"TAXTOTALS""TAXTOTALS""TAXTYPE""T1""TAXTOTALS""TAXTYPE""T4"',
        ),
    ],
)
def test_serialize(value, expected):
    assert serialize(value) == expected


def test_uuid_format():
    uuid = receipt()["header"]["uuid"]
    assert len(uuid) == 64
    assert all(character in "0123456789abcdef" for character in uuid)


def test_uuid_excludes_itself():
    payload = receipt()
    assert receipt_uuid(payload) == payload["header"]["uuid"]


def test_uuid_changes_with_content():
    assert receipt()["header"]["uuid"] != receipt(total=11.41)["header"]["uuid"]


def test_previous_uuid():
    first = receipt()
    second = receipt(previous_uuid=first["header"]["uuid"])
    assert second["header"]["previousUUID"] == first["header"]["uuid"]


def test_receipt_types():
    assert receipt()["documentType"] == {"receiptType": "s", "typeVersion": "1.2"}
    returned = receipt(kind="return", reference_uuid="abc")
    assert returned["documentType"]["receiptType"] == "r"
    assert returned["header"]["referenceUUID"] == "abc"
