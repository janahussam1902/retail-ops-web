import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog.models import Location
from ..core.errors import NotFoundError, ValidationError
from .document import build_receipt
from .models import FiscalDocument, PosDevice
from .render import render_receipt

BUYER_ID_FROM_MINOR = 150_000_00


def lock_device(
    session: Session, location_id: int, device_id: int | None = None
) -> PosDevice | None:
    """The given device, or the first active one of the branch."""
    stmt = select(PosDevice).where(
        PosDevice.location_id == location_id, PosDevice.status == "active"
    )
    if device_id is not None:
        stmt = stmt.where(PosDevice.id == device_id)
    device = session.scalar(stmt.order_by(PosDevice.id).limit(1))
    if device is None:
        return None
    session.execute(
        select(PosDevice.id).where(PosDevice.id == device.id).with_for_update()
    )
    session.refresh(device)
    return device


def branch_address(location: Location) -> dict | None:
    address = {
        "country": "EG",
        "governate": location.governate,
        "regionCity": location.region_city,
        "street": location.street,
        "buildingNumber": location.building_number,
    }
    return address if all(address.values()) else None


def receipt_buyer(buyer: dict | None, total_minor: int) -> dict[str, str]:
    buyer = buyer or {"type": "P"}
    if total_minor >= BUYER_ID_FROM_MINOR and not (buyer.get("id") and buyer.get("name")):
        raise ValidationError("a receipt of EGP 150,000 or more needs the buyer id and name")
    return buyer


def receipt_body(
    *, seller: dict, buyer: dict, prepared: list[dict], total_minor: int, payment_method: str
) -> dict[str, object]:
    lines = document_lines(prepared)
    net_minor = sum(_net(row) for row in prepared)
    body = {
        "seller": seller,
        "buyer": buyer,
        "itemData": lines,
        "totalSales": net_minor / 100,
        "netAmount": net_minor / 100,
        "totalAmount": total_minor / 100,
        "taxTotals": document_tax_totals(prepared),
        "paymentMethod": payment_method,
    }
    if not body["taxTotals"]:
        del body["taxTotals"]
    return body


def write_document(
    session: Session,
    *,
    device: PosDevice,
    sale_id: int,
    body: dict,
    issued_at: datetime,
    kind: str = "sale",
    reference_uuid: str | None = None,
    return_id: int | None = None,
) -> FiscalDocument:
    payload = build_receipt(
        kind=kind,
        receipt_number=f"{device.serial_number}-{device.next_sequence:06d}",
        issued_at=issued_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        body=body,
        previous_uuid=device.last_uuid,
        reference_uuid=reference_uuid,
    )
    document = FiscalDocument(
        sale_id=sale_id,
        return_id=return_id,
        kind=kind,
        device_id=device.id,
        sequence_no=device.next_sequence,
        uuid=payload["header"]["uuid"],
        previous_uuid=device.last_uuid,
        # the UUID depends on the order of the keys, send this text as it is
        payload=json.dumps(payload, ensure_ascii=False),
        state="pending",
        attempts=0,
        created_at=issued_at,
    )
    session.add(document)
    device.next_sequence += 1
    device.last_uuid = document.uuid
    device.last_issued_at = issued_at
    session.flush()
    return document


def sale_document(session: Session, sale_id: int) -> FiscalDocument | None:
    return session.scalar(
        select(FiscalDocument).where(
            FiscalDocument.sale_id == sale_id, FiscalDocument.kind == "sale"
        )
    )


def printed_receipt(session: Session, sale_id: int, *, reprint: bool) -> str:
    document = sale_document(session, sale_id)
    if document is None:
        raise NotFoundError(f"sale {sale_id} has no receipt document")
    return render_receipt(json.loads(document.payload), reprint=reprint)


def write_return(
    session: Session,
    *,
    sale_id: int,
    issued_at: datetime,
    payment_method: str,
    prepared: list[dict] | None = None,
    return_id: int | None = None,
) -> FiscalDocument | None:
    """Return receipt on the device that issued the sale, for the given lines or all of them."""
    original = sale_document(session, sale_id)
    if original is None or original.state == "expired":
        return None
    device = session.get(
        PosDevice, original.device_id, with_for_update=True, populate_existing=True
    )
    body = json.loads(original.payload)
    if prepared is None:
        del body["header"], body["documentType"]
        body["paymentMethod"] = payment_method
    else:
        body = receipt_body(
            seller=body["seller"],
            buyer=body["buyer"],
            prepared=prepared,
            total_minor=sum(row["line_total_minor"] for row in prepared),
            payment_method=payment_method,
        )
    return write_document(
        session,
        device=device,
        sale_id=sale_id,
        body=body,
        issued_at=issued_at,
        kind="return",
        reference_uuid=original.uuid,
        return_id=return_id,
    )


def _net(row: dict) -> int:
    return row["line_total_minor"] if row["net_minor"] is None else row["net_minor"]


def document_lines(prepared: list[dict]) -> list[dict]:
    lines = []
    for row in prepared:
        gross = row["line_total_minor"]
        net = _net(row)
        line = {
            "internalCode": str(row["product_id"]),
            "description": row["description"],
            "itemType": row["item_type"],
            "itemCode": row["item_code"],
            "unitType": row["unit_type"],
            "quantity": row["quantity"],
            "unitPrice": round(net / 100 / row["quantity"], 5),
            "netSale": net / 100,
            "totalSale": net / 100,
            "total": gross / 100,
        }
        if row["tax_type"]:
            line["taxableItems"] = [
                {
                    "taxType": row["tax_type"],
                    "subType": row["tax_subtype"] or "",
                    "amount": row["tax_minor"] / 100,
                    "rate": row["rate_bp"] / 100,
                }
            ]
        lines.append(line)
    return lines


def document_tax_totals(prepared: list[dict]) -> list[dict]:
    totals: dict[str, int] = {}
    for row in prepared:
        if row["tax_type"]:
            totals[row["tax_type"]] = totals.get(row["tax_type"], 0) + row["tax_minor"]
    return [
        {"taxType": tax_type, "amount": amount / 100}
        for tax_type, amount in sorted(totals.items())
    ]


def payment_code(methods: set[str]) -> str:
    # ETA codes: C cash, V card, O other
    if len(methods) > 1:
        return "O"
    return "C" if methods == {"cash"} else "V"
