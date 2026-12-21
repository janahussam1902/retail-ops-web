from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..catalog.service import CatalogService
from ..core.errors import ConflictError, NotFoundError, ValidationError
from ..inventory.service import InventoryService
from .models import GoodsReceipt, PurchaseOrder, PurchaseOrderLine, Supplier
from .repository import PurchasingRepository


class PurchasingService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = PurchasingRepository(session)
        self.catalog = CatalogService(session)
        self.inventory = InventoryService(session)

    def create_supplier(self, code: str, name: str, email: str | None) -> Supplier:
        if self.repo.supplier_by_code(code):
            raise ConflictError(f"supplier {code} already exists")
        try:
            return self.repo.add_supplier(Supplier(code=code, name=name, email=email))
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(f"supplier {code} already exists") from exc

    def suppliers(self) -> list[Supplier]:
        return self.repo.suppliers()

    def create_order(
        self, supplier_id: int, location_id: int, lines: list[dict], actor: str
    ) -> PurchaseOrder:
        supplier = self.repo.supplier_by_id(supplier_id)
        if supplier is None:
            raise NotFoundError(f"supplier {supplier_id} does not exist")
        if not supplier.is_active:
            raise ConflictError(f"supplier {supplier.code} is not active")
        self.catalog.require_location(location_id)
        if not lines:
            raise ValidationError("a purchase order needs at least one line")

        order = PurchaseOrder(
            reference=self.repo.next_order_reference(),
            supplier_id=supplier_id,
            location_id=location_id,
            created_by=actor,
        )
        self.catalog.require_products([line["product_id"] for line in lines])
        for line in lines:
            if line["quantity"] <= 0:
                raise ValidationError("ordered quantity must be positive")
            order.lines.append(
                PurchaseOrderLine(
                    product_id=line["product_id"],
                    quantity_ordered=line["quantity"],
                    unit_cost_minor=line.get("unit_cost_minor", 0),
                )
            )
        return self.repo.add_order(order)

    def order(self, order_id: int) -> PurchaseOrder:
        order = self.repo.order_by_id(order_id)
        if order is None:
            raise NotFoundError(f"purchase order {order_id} does not exist")
        return order

    def orders(
        self, status: str | None, limit: int, allowed: frozenset[int] | None = None
    ) -> list[PurchaseOrder]:
        return self.repo.orders(status, limit, allowed)

    def _locked_order(self, order_id: int) -> PurchaseOrder:
        order = self.order(order_id)
        self.repo.lock_order(order_id)
        self.session.refresh(order)
        return order

    def receive(
        self,
        order_id: int,
        lines: list[dict],
        actor: str,
        client_reference: str | None = None,
    ) -> tuple[GoodsReceipt, PurchaseOrder]:
        order = self._locked_order(order_id)
        if client_reference:
            existing = self.repo.receipt_by_client_reference(order.id, client_reference)
            if existing is not None:
                sent = sorted((line["order_line_id"], line["quantity"]) for line in lines)
                if sent != self.repo.receipt_quantities(existing.id):
                    raise ConflictError(
                        f"client reference {client_reference} was used for another receipt"
                    )
                return existing, order
        if order.status in ("cancelled", "closed"):
            raise ConflictError(f"purchase order {order.reference} is {order.status}")
        if order.status == "received":
            raise ConflictError(f"purchase order {order.reference} is fully received")
        if not lines:
            raise ValidationError("a receipt needs at least one line")

        by_id = {line.id: line for line in order.lines}
        for line in lines:
            order_line = by_id.get(line["order_line_id"])
            if order_line is None:
                raise NotFoundError(
                    f"line {line['order_line_id']} is not part of {order.reference}"
                )
            if line["quantity"] <= 0:
                raise ValidationError("received quantity must be positive")
            remaining = order_line.quantity_ordered - order_line.quantity_received
            if line["quantity"] > remaining:
                raise ValidationError(
                    f"line {order_line.id} has {remaining} units outstanding, "
                    f"the receipt claims {line['quantity']}"
                )
            order_line.quantity_received += line["quantity"]

        self.inventory.move(
            order.location_id,
            [(by_id[line["order_line_id"]].product_id, line["quantity"]) for line in lines],
            "receipt",
            order.reference,
            "goods receipt",
            actor,
        )
        # numbered after the stock locks, the counter is shared by all branches
        receipt = GoodsReceipt(
            reference=self.repo.next_receipt_reference(),
            order_id=order.id,
            client_reference=client_reference,
            received_by=actor,
        )
        self.repo.add_receipt(receipt, lines)
        fully_received = all(
            line.quantity_received == line.quantity_ordered for line in order.lines
        )
        order.status = "received" if fully_received else "partially_received"
        self.session.flush()
        return receipt, order

    def close(self, order_id: int, reason: str, actor: str) -> PurchaseOrder:
        """The rest of the order will not arrive."""
        order = self._locked_order(order_id)
        if order.status != "partially_received":
            raise ConflictError(
                f"purchase order {order.reference} is {order.status}, only a partly received "
                "order can be closed"
            )
        order.status = "closed"
        order.closed_by = actor
        order.close_reason = reason
        self.session.flush()
        return order

    def cancel(self, order_id: int) -> PurchaseOrder:
        order = self._locked_order(order_id)
        if order.status in ("received", "closed"):
            raise ConflictError(f"purchase order {order.reference} is already {order.status}")
        if any(line.quantity_received for line in order.lines):
            raise ConflictError(
                f"purchase order {order.reference} has stock received against it"
            )
        order.status = "cancelled"
        self.session.flush()
        return order

