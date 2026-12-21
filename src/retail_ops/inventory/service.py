from sqlalchemy.orm import Session

from ..catalog.service import CatalogService
from ..core.errors import ConflictError, InsufficientStockError, ValidationError
from .models import MOVEMENT_REASONS, StockLevel, StockMovement
from .repository import InventoryRepository


class InventoryService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = InventoryRepository(session)
        self.catalog = CatalogService(session)

    def lock(self, location_id: int, product_ids: list[int]) -> dict[int, StockLevel]:
        self.repo.create_missing_rows(location_id, product_ids)
        return self.repo.lock_stock(location_id, product_ids)

    def move(
        self,
        location_id: int,
        changes: list[tuple[int, int]],
        reason: str,
        reference: str | None,
        note: str | None,
        actor: str,
        client_reference: str | None = None,
    ) -> tuple[list[StockMovement], dict[int, StockLevel]]:
        """Apply (product_id, delta) changes at one location and write the ledger."""
        if reason not in MOVEMENT_REASONS:
            raise ValidationError(f"{reason} is not a movement reason")
        if any(delta == 0 for _, delta in changes):
            raise ValidationError("a movement needs a non-zero delta")
        self.catalog.require_location(location_id)
        rows = self.lock(location_id, [product_id for product_id, _ in changes])
        movements = []
        for product_id, delta in changes:
            row = rows[product_id]
            if row.quantity + delta < 0:
                raise InsufficientStockError(
                    f"location {location_id} holds {row.quantity} units of product "
                    f"{product_id}, {-delta} are needed"
                )
            row.quantity += delta
            movements.append(
                StockMovement(
                    location_id=location_id,
                    product_id=product_id,
                    quantity_delta=delta,
                    reason=reason,
                    reference=reference,
                    note=note,
                    client_reference=client_reference,
                    created_by=actor,
                )
            )
        self.session.add_all(movements)
        self.session.flush()
        return movements, rows

    def _move_one(
        self,
        location_id: int,
        product_id: int,
        delta: int,
        reason: str,
        reference: str | None,
        note: str | None,
        actor: str,
        client_reference: str | None = None,
    ) -> tuple[StockMovement, StockLevel]:
        self.catalog.require_location(location_id)
        self.catalog.require_product(product_id, active=False)
        if client_reference:
            rows = self.lock(location_id, [product_id])
            existing = self.repo.movement_by_client_reference(
                location_id, product_id, client_reference
            )
            if existing is not None:
                if (existing.reason, existing.quantity_delta) != (reason, delta):
                    raise ConflictError(
                        f"client reference {client_reference} was used for another movement"
                    )
                return existing, rows[product_id]
        # checked after the retry, an inactive product can only be adjusted
        if reason != "adjustment":
            self.catalog.require_product(product_id)
        movements, rows = self.move(
            location_id, [(product_id, delta)], reason, reference, note, actor, client_reference
        )
        return movements[0], rows[product_id]

    def receive(self, location_id: int, product_id: int, quantity: int,
                reference: str | None, note: str | None, actor: str,
                client_reference: str | None = None):
        if quantity <= 0:
            raise ValidationError("quantity must be positive")
        return self._move_one(
            location_id, product_id, quantity, "receipt", reference, note, actor, client_reference
        )

    def issue(self, location_id: int, product_id: int, quantity: int,
              reference: str | None, note: str | None, actor: str,
              client_reference: str | None = None):
        if quantity <= 0:
            raise ValidationError("quantity must be positive")
        return self._move_one(
            location_id, product_id, -quantity, "issue", reference, note, actor, client_reference
        )

    def adjust(self, location_id: int, product_id: int, quantity_delta: int,
               note: str, actor: str, reference: str | None = None,
               client_reference: str | None = None):
        if not note or not note.strip():
            raise ValidationError("an adjustment needs a note")
        return self._move_one(
            location_id,
            product_id,
            quantity_delta,
            "adjustment",
            reference,
            note,
            actor,
            client_reference,
        )

    def reconciliation(self, location_id: int | None) -> dict:
        rows = self.repo.ledger_and_balance(location_id)
        differences = [
            {
                "location_id": location,
                "product_id": product,
                "ledger_quantity": ledger,
                "balance_quantity": balance,
            }
            for location, product, ledger, balance in rows
            if ledger != balance
        ]
        return {"checked": len(rows), "discrepancies": differences}

    def stock(
        self,
        location_id: int | None,
        product_id: int | None,
        limit: int,
        offset: int,
        allowed: frozenset[int] | None = None,
    ) -> list[StockLevel]:
        return self.repo.stock_query(location_id, product_id, limit, offset, allowed)

    def movements(
        self,
        location_id: int | None,
        product_id: int | None,
        limit: int,
        allowed: frozenset[int] | None = None,
    ) -> list[StockMovement]:
        return self.repo.movements(location_id, product_id, limit, allowed)

