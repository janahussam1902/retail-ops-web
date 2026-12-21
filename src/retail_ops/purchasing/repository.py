from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.counters import next_number
from .models import (
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseOrder,
    Supplier,
)


class PurchasingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def supplier_by_code(self, code: str) -> Supplier | None:
        return self.session.scalar(select(Supplier).where(Supplier.code == code))

    def supplier_by_id(self, supplier_id: int) -> Supplier | None:
        return self.session.get(Supplier, supplier_id)

    def add_supplier(self, supplier: Supplier) -> Supplier:
        self.session.add(supplier)
        self.session.flush()
        return supplier

    def suppliers(self) -> list[Supplier]:
        return list(self.session.scalars(select(Supplier).order_by(Supplier.code)))

    def order_by_id(self, order_id: int) -> PurchaseOrder | None:
        return self.session.get(PurchaseOrder, order_id)

    def add_order(self, order: PurchaseOrder) -> PurchaseOrder:
        self.session.add(order)
        self.session.flush()
        return order

    def orders(
        self, status: str | None, limit: int, allowed: frozenset[int] | None = None
    ) -> list[PurchaseOrder]:
        stmt = select(PurchaseOrder).order_by(PurchaseOrder.id.desc()).limit(limit)
        if status is not None:
            stmt = stmt.where(PurchaseOrder.status == status)
        if allowed is not None:
            stmt = stmt.where(PurchaseOrder.location_id.in_(allowed))
        return list(self.session.scalars(stmt))

    def next_order_reference(self) -> str:
        return f"PO-{next_number(self.session, 'purchase_order'):06d}"

    def next_receipt_reference(self) -> str:
        return f"GR-{next_number(self.session, 'goods_receipt'):06d}"

    def add_receipt(self, receipt: GoodsReceipt, lines: list[dict]) -> None:
        self.session.add(receipt)
        self.session.flush()
        self.session.add_all(GoodsReceiptLine(receipt_id=receipt.id, **line) for line in lines)

    def lock_order(self, order_id: int) -> bool:
        row = self.session.execute(
            select(PurchaseOrder.id).where(PurchaseOrder.id == order_id).with_for_update()
        ).first()
        return row is not None

    def receipt_by_client_reference(
        self, order_id: int, client_reference: str
    ) -> GoodsReceipt | None:
        return self.session.scalar(
            select(GoodsReceipt).where(
                GoodsReceipt.order_id == order_id,
                GoodsReceipt.client_reference == client_reference,
            )
        )

    def receipt_quantities(self, receipt_id: int) -> list[tuple[int, int]]:
        rows = self.session.execute(
            select(GoodsReceiptLine.order_line_id, GoodsReceiptLine.quantity).where(
                GoodsReceiptLine.receipt_id == receipt_id
            )
        )
        return sorted((row[0], row[1]) for row in rows)

    def receipts_for_order(self, order_id: int) -> list[GoodsReceipt]:
        stmt = (
            select(GoodsReceipt)
            .where(GoodsReceipt.order_id == order_id)
            .order_by(GoodsReceipt.id)
        )
        return list(self.session.scalars(stmt))

