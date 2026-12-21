"""Goods that come back after a sale, in full or in part."""
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.counters import next_number
from ..core.errors import ConflictError, NotFoundError, ValidationError
from ..fiscal.tax import round_half_up
from ..fiscal.writer import payment_code, write_return
from ..inventory.service import InventoryService
from .models import Sale, SaleLine, SaleReturn, SaleReturnLine
from .service import PosService


def _share(amount: int | None, quantity: int, before: int, now: int) -> int | None:
    """Part of a line amount for units before+1 to before+now, the parts add up to the amount."""
    if amount is None:
        return None
    return round_half_up(amount * (before + now), quantity) - round_half_up(
        amount * before, quantity
    )


class ReturnService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.pos = PosService(session)
        self.inventory = InventoryService(session)

    def returns(self, sale_id: int) -> list[SaleReturn]:
        return list(
            self.session.scalars(
                select(SaleReturn).where(SaleReturn.sale_id == sale_id).order_by(SaleReturn.id)
            )
        )

    def create(
        self,
        sale_id: int,
        shift_id: int,
        lines: list[dict],
        reason: str,
        client_reference: str,
        actor: str,
        refund_card_minor: int | None = None,
    ) -> SaleReturn:
        sale = self.pos.lock_sale(sale_id)
        existing = self._retried(sale, shift_id, client_reference, lines, refund_card_minor)
        if existing is not None:
            return existing
        shift = self.pos.lock_open_shift(shift_id)
        if shift.location_id != sale.location_id:
            raise ValidationError("the shift belongs to another branch")

        prepared = self._prepared(sale, lines)
        total = sum(row["line_total_minor"] for row in prepared)
        card, cash = self._refund(sale, total, refund_card_minor)

        self.inventory.lock(sale.location_id, [row["product_id"] for row in prepared])
        number = next_number(self.session, "return", str(sale.location_id))
        reference = f"{sale.reference.rpartition('-')[0]}-R{number:06d}"
        self.inventory.move(
            sale.location_id,
            [(row["product_id"], row["quantity"]) for row in prepared],
            "sale_return",
            reference,
            f"return of {sale.reference}",
            actor,
        )
        saved = SaleReturn(
            reference=reference,
            client_reference=client_reference,
            sale_id=sale.id,
            shift_id=shift.id,
            location_id=sale.location_id,
            total_minor=total,
            refund_cash_minor=cash,
            refund_card_minor=card,
            reason=reason,
            created_by=actor,
            lines=[
                SaleReturnLine(
                    sale_line_id=row["sale_line_id"],
                    quantity=row["quantity"],
                    line_total_minor=row["line_total_minor"],
                    net_minor=row["net_minor"],
                    tax_minor=row["tax_minor"],
                )
                for row in prepared
            ],
        )
        self.session.add(saved)
        self.session.flush()
        refunds = {"cash": cash, "card": card}
        write_return(
            self.session,
            sale_id=sale.id,
            return_id=saved.id,
            issued_at=datetime.now(UTC),
            payment_method=payment_code({method for method, amount in refunds.items() if amount}),
            prepared=prepared,
        )
        return saved

    def _retried(
        self,
        sale: Sale,
        shift_id: int,
        client_reference: str,
        lines: list[dict],
        card: int | None,
    ) -> SaleReturn | None:
        saved = self.session.scalar(
            select(SaleReturn).where(
                SaleReturn.location_id == sale.location_id,
                SaleReturn.client_reference == client_reference,
            )
        )
        if saved is None:
            return None
        sent = sorted((line["sale_line_id"], line["quantity"]) for line in lines)
        same = sent == sorted((line.sale_line_id, line.quantity) for line in saved.lines)
        same = same and card in (None, saved.refund_card_minor)
        if (saved.sale_id, saved.shift_id) != (sale.id, shift_id) or not same:
            raise ConflictError(f"client reference {client_reference} was used for another return")
        return saved

    def _returned(self, sale_id: int) -> dict[int, int]:
        rows = self.session.execute(
            select(SaleReturnLine.sale_line_id, func.sum(SaleReturnLine.quantity))
            .join(SaleReturn, SaleReturn.id == SaleReturnLine.return_id)
            .where(SaleReturn.sale_id == sale_id)
            .group_by(SaleReturnLine.sale_line_id)
        )
        return {row[0]: int(row[1]) for row in rows}

    def _prepared(self, sale: Sale, lines: list[dict]) -> list[dict]:
        sold = {line.id: line for line in sale.lines}
        returned = self._returned(sale.id)
        prepared = []
        for line in lines:
            original = sold.get(line["sale_line_id"])
            if original is None:
                raise NotFoundError(
                    f"line {line['sale_line_id']} is not part of sale {sale.reference}"
                )
            before = returned.get(original.id, 0)
            if line["quantity"] > original.quantity - before:
                raise ValidationError(
                    f"line {original.id} has {original.quantity - before} units left to return"
                )
            returned[original.id] = before + line["quantity"]
            prepared.append(self._row(original, before, line["quantity"]))
        return prepared

    @staticmethod
    def _row(line: SaleLine, before: int, quantity: int) -> dict:
        total = line.unit_price_minor * quantity
        net = _share(line.net_minor, line.quantity, before, quantity)
        return {
            "sale_line_id": line.id,
            "product_id": line.product_id,
            "description": line.description or "",
            "quantity": quantity,
            "line_total_minor": total,
            "net_minor": net,
            "tax_minor": None if net is None else total - net,
            "tax_type": line.tax_type,
            "tax_subtype": line.tax_subtype,
            "rate_bp": line.rate_bp,
            "item_type": line.item_type,
            "item_code": line.item_code,
            "unit_type": line.unit_type,
        }

    def _refund(self, sale: Sale, total: int, card: int | None) -> tuple[int, int]:
        """Card and cash parts. The card part cannot pass what is left of the card payment."""
        paid = sum(p.amount_minor for p in sale.payments if p.method == "card")
        refunded = self.session.scalar(
            select(func.sum(SaleReturn.refund_card_minor)).where(SaleReturn.sale_id == sale.id)
        )
        left = min(paid - int(refunded or 0), total)
        if card is None:
            card = left
        if card > left:
            raise ValidationError(f"at most {left} can go back to the card")
        return card, total - card
