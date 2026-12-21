import json
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..catalog.models import Location
from ..core.config import get_settings
from ..core.counters import next_number
from ..core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from ..core.newest import newest_ids
from ..fiscal.tax import extract, profiles_on, rate_of
from ..fiscal.writer import (
    branch_address,
    lock_device,
    payment_code,
    receipt_body,
    receipt_buyer,
    sale_document,
    write_document,
    write_return,
)
from ..inventory.service import InventoryService
from .models import Payment, Sale, SaleLine, SaleReturn, Shift
from .schemas import SaleFilters
from .shifts import ShiftService, utcnow


class PosService(ShiftService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.inventory = InventoryService(session)

    def _next_reference(self, location_code: str) -> str:
        return f"{location_code}-{next_number(self.session, 'sale', location_code):06d}"

    def retried_sale(
        self,
        location_id: int,
        client_reference: str | None,
        lines: list[dict],
        payments: list[dict],
        cashier: str,
        buyer: dict | None = None,
    ) -> Sale | None:
        """The sale already saved under this reference, if it is the same sale."""
        if not client_reference:
            return None
        sale = self.session.scalar(
            select(Sale).where(
                Sale.location_id == location_id, Sale.client_reference == client_reference
            )
        )
        if sale is None:
            return None
        sent = (
            cashier,
            sorted((line["product_id"], line["quantity"]) for line in lines),
            sorted(
                (p["method"], p["amount_minor"], p.get("terminal_reference") or "")
                for p in payments
            ),
        )
        saved = (
            sale.cashier_email,
            sorted((line.product_id, line.quantity) for line in sale.lines),
            sorted(
                (p.method, p.amount_minor, p.terminal_reference or "") for p in sale.payments
            ),
        )
        # the buyer is kept on the receipt only
        document = sale_document(self.session, sale.id)
        buyer = buyer or {"type": "P"}
        if document is not None:
            sent += (buyer,)
            saved += (json.loads(document.payload).get("buyer", buyer),)
        if sent != saved:
            raise ConflictError(
                f"client reference {client_reference} was used for another sale"
            )
        return sale

    def create_sale(
        self,
        shift_id: int,
        lines: list[dict],
        payments: list[dict],
        cashier: str,
        client_reference: str | None = None,
        buyer: dict | None = None,
    ) -> Sale:
        if not lines:
            raise ValidationError("a sale needs at least one line")
        if not payments:
            raise ValidationError("a sale needs at least one payment")

        location_id = self.shift(shift_id).location_id
        try:
            shift = self.lock_open_shift(shift_id)
            # looked up after the lock, the first request may have just committed
            existing = self.retried_sale(
                location_id, client_reference, lines, payments, cashier, buyer
            )
            if existing is not None:
                return existing
            return self._create_sale(shift, lines, payments, cashier, client_reference, buyer)
        except IntegrityError as exc:
            self.session.rollback()
            existing = self.retried_sale(
                location_id, client_reference, lines, payments, cashier, buyer
            )
            if existing is not None:
                return existing
            raise ConflictError("the sale could not be written") from exc

    def _priced_lines(self, lines: list[dict]) -> list[dict]:
        products = self.catalog.require_products([line["product_id"] for line in lines])
        prepared = []
        for line in lines:
            product = products[line["product_id"]]
            if product.price_minor <= 0:
                raise ConflictError(f"product {product.sku} has no price")
            prepared.append(
                {
                    "product_id": product.id,
                    "description": product.name,
                    "quantity": line["quantity"],
                    "unit_price_minor": product.price_minor,
                    "line_total_minor": product.price_minor * line["quantity"],
                }
            )
        self._add_tax(prepared)
        return prepared

    def _create_sale(
        self,
        shift: Shift,
        lines: list[dict],
        payments: list[dict],
        cashier: str,
        client_reference: str | None,
        buyer: dict | None,
    ) -> Sale:
        if shift.cashier_email != cashier:
            raise ForbiddenError("this shift belongs to another cashier")
        location = self.catalog.require_location(shift.location_id)
        prepared = self._priced_lines(lines)
        total = sum(row["line_total_minor"] for row in prepared)

        paid = sum(payment["amount_minor"] for payment in payments)
        if paid < total:
            raise ValidationError(f"payments cover {paid} of {total} minor units")
        card_paid = sum(p["amount_minor"] for p in payments if p["method"] == "card")
        if card_paid > total:
            raise ValidationError("a card payment cannot exceed the sale total")

        # stock is locked before the number, the counter is shared by the whole branch
        self.inventory.lock(location.id, [row["product_id"] for row in prepared])
        reference = self._next_reference(location.code)
        self.inventory.move(
            location.id,
            [(row["product_id"], -row["quantity"]) for row in prepared],
            "sale",
            reference,
            "pos sale",
            cashier,
        )
        sale = Sale(
            reference=reference,
            client_reference=client_reference,
            shift_id=shift.id,
            location_id=location.id,
            cashier_email=cashier,
            total_minor=total,
            lines=[SaleLine(**row) for row in prepared],
            payments=[Payment(**payment) for payment in payments],
        )
        self.session.add(sale)
        self.session.flush()
        methods = {payment["method"] for payment in payments}
        self._write_fiscal_document(sale, location, shift.device_id, prepared, methods, buyer)
        self.session.refresh(sale)
        return sale

    def _add_tax(self, prepared: list[dict]) -> None:
        settings = get_settings()
        today = datetime.now(ZoneInfo(settings.business_timezone)).date()
        profiles = profiles_on(self.session, [row["product_id"] for row in prepared], today)
        for row in prepared:
            profile = profiles.get(row["product_id"])
            rate = rate_of(profile)
            coded = profile is not None and profile.item_code and (
                not profile.tax_type or profile.tax_subtype
            )
            if settings.fiscal_mode == "required" and (rate is None or not coded):
                raise ConflictError(f"product {row['product_id']} has no usable tax profile")
            tax = extract(row["line_total_minor"], rate) if rate is not None else None
            row.update(
                net_minor=tax.net_minor if tax else None,
                tax_minor=tax.tax_minor if tax else None,
                tax_type=profile.tax_type if tax else None,
                tax_subtype=profile.tax_subtype if tax else None,
                rate_bp=rate,
                item_type=profile.item_type if profile else "EGS",
                item_code=profile.item_code if profile else "",
                unit_type=profile.unit_type if profile else "EA",
            )

    def _write_fiscal_document(
        self,
        sale: Sale,
        location: Location,
        device_id: int | None,
        prepared: list[dict],
        methods: set[str],
        buyer: dict | None,
    ) -> None:
        settings = get_settings()
        device = lock_device(self.session, sale.location_id, device_id)
        address = branch_address(location)
        if settings.fiscal_mode == "required":
            if device is None:
                raise ConflictError(f"branch {location.code} has no active fiscal device")
            if address is None:
                raise ConflictError(f"branch {location.code} has no address")
        if device is None:
            return
        seller = {
            "rin": settings.seller_rin,
            "companyTradeName": settings.seller_name,
            "branchCode": location.code,
            "branchAddress": address or {},
            "deviceSerialNumber": device.serial_number,
            "activityCode": settings.seller_activity_code,
        }
        body = receipt_body(
            seller=seller,
            buyer=receipt_buyer(buyer, sale.total_minor),
            prepared=prepared,
            total_minor=sale.total_minor,
            payment_method=payment_code(methods),
        )
        try:
            write_document(
                self.session, device=device, sale_id=sale.id, body=body, issued_at=utcnow()
            )
        except Exception as exc:
            raise ConflictError("the fiscal document for this sale could not be built") from exc

    def void_sale(
        self,
        sale_id: int,
        reason: str,
        actor: str,
        refund_card_minor: int | None = None,
    ) -> Sale:
        sale = self.lock_sale(sale_id)
        if self.session.scalar(select(SaleReturn.id).where(SaleReturn.sale_id == sale_id).limit(1)):
            raise ConflictError(f"sale {sale.reference} already has a return")
        if not reason or not reason.strip():
            raise ValidationError("a void needs a reason")
        shift = self.session.get(
            Shift, sale.shift_id, with_for_update=True, populate_existing=True
        )
        if shift is None or shift.status != "open":
            raise ConflictError(
                f"sale {sale.reference} belongs to a closed shift, which needs a return"
            )
        card_paid = sum(p.amount_minor for p in sale.payments if p.method == "card")
        if refund_card_minor is None:
            refund_card_minor = card_paid
        if refund_card_minor > card_paid:
            raise ValidationError("the card refund cannot exceed the card payment")
        refund_cash_minor = sale.total_minor - refund_card_minor
        result = self.session.execute(
            update(Sale)
            .where(Sale.id == sale.id, Sale.voided_at.is_(None))
            .values(
                voided_at=utcnow(),
                voided_by=actor,
                void_reason=reason,
                refund_cash_minor=refund_cash_minor,
                refund_card_minor=refund_card_minor,
            )
        )
        if result.rowcount != 1:
            raise ConflictError(f"sale {sale.reference} was voided by someone else")
        self.inventory.move(
            sale.location_id,
            [(line.product_id, line.quantity) for line in sale.lines],
            "sale_void",
            sale.reference,
            "sale voided",
            actor,
        )
        refunds = {"cash": refund_cash_minor, "card": refund_card_minor}
        write_return(
            self.session,
            sale_id=sale.id,
            issued_at=utcnow(),
            payment_method=payment_code({method for method, amount in refunds.items() if amount}),
        )
        return self.sale(sale_id)

    def lock_sale(self, sale_id: int) -> Sale:
        """A sale that is not voided, locked so it is refunded by one request at a time."""
        sale = self.session.execute(
            select(Sale).where(Sale.id == sale_id).with_for_update()
        ).scalar_one_or_none()
        if sale is None:
            raise NotFoundError(f"sale {sale_id} does not exist")
        if sale.voided_at is not None:
            raise ConflictError(f"sale {sale.reference} is already voided")
        return sale

    def sales(
        self,
        filters: SaleFilters,
        allowed: frozenset[int] | None = None,
    ) -> list[Sale]:
        conditions = []
        for column in ("location_id", "shift_id", "reference", "client_reference"):
            value = getattr(filters, column)
            if value is not None:
                conditions.append(getattr(Sale, column) == value)
        if filters.since is not None:
            conditions.append(Sale.created_at >= filters.since.astimezone(UTC))
        if filters.before_id is not None:
            conditions.append(Sale.id < filters.before_id)
        stmt = select(Sale).order_by(Sale.id.desc()).limit(filters.limit)
        if allowed is None:
            return list(self.session.scalars(stmt.where(*conditions)))
        if not allowed:
            return []
        newest = newest_ids(Sale, allowed, filters.limit, conditions)
        return list(self.session.scalars(stmt.where(Sale.id.in_(newest))))

    def sale(self, sale_id: int) -> Sale:
        sale = self.session.get(Sale, sale_id)
        if sale is None:
            raise NotFoundError(f"sale {sale_id} does not exist")
        return sale
