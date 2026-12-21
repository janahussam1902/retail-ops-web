from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ..catalog.service import CatalogService
from ..core.errors import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from ..inventory.service import InventoryService
from .models import Transfer, TransferLine
from .repository import TransferRepository


def utcnow() -> datetime:
    return datetime.now(UTC)


class TransferService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = TransferRepository(session)
        self.catalog = CatalogService(session)
        self.inventory = InventoryService(session)

    def create(
        self, from_location_id: int, to_location_id: int, lines: list[dict], actor: str
    ) -> Transfer:
        if from_location_id == to_location_id:
            raise ValidationError("a transfer needs two different locations")
        self.catalog.require_location(from_location_id)
        self.catalog.require_location(to_location_id)
        if not lines:
            raise ValidationError("a transfer needs at least one line")

        self.catalog.require_products([line["product_id"] for line in lines])
        transfer = Transfer(
            reference=self.repo.next_reference(),
            from_location_id=from_location_id,
            to_location_id=to_location_id,
            created_by=actor,
        )
        for line in lines:
            if line["quantity"] <= 0:
                raise ValidationError("transfer quantities must be positive")
            transfer.lines.append(
                TransferLine(product_id=line["product_id"], quantity=line["quantity"])
            )
        return self.repo.add(transfer)

    def transfer(self, transfer_id: int) -> Transfer:
        transfer = self.repo.by_id(transfer_id)
        if transfer is None:
            raise NotFoundError(f"transfer {transfer_id} does not exist")
        return transfer

    def list(
        self, status: str | None, limit: int, allowed: frozenset[int] | None = None
    ) -> list[Transfer]:
        return self.repo.list(status, limit, allowed)

    def dispatch(self, transfer_id: int, actor: str) -> Transfer:
        self.repo.lock(transfer_id)
        transfer = self.transfer(transfer_id)
        if transfer.status != "ready":
            raise ConflictError(f"transfer {transfer.reference} is {transfer.status}")

        if not self.repo.transition(
            transfer.id, "ready", {"status": "in_transit", "dispatched_at": utcnow()}
        ):
            raise ConflictError(f"transfer {transfer.reference} was dispatched by another request")

        self.inventory.move(
            transfer.from_location_id,
            [(line.product_id, -line.quantity) for line in transfer.lines],
            "transfer_out",
            transfer.reference,
            "transfer dispatched",
            actor,
        )

        self.session.refresh(transfer)
        return transfer

    def receive(self, transfer_id: int, actor: str) -> Transfer:
        self.repo.lock(transfer_id)
        transfer = self.transfer(transfer_id)
        if transfer.status != "in_transit":
            raise ConflictError(f"transfer {transfer.reference} is {transfer.status}")

        if not self.repo.transition(
            transfer.id, "in_transit", {"status": "done", "received_at": utcnow()}
        ):
            raise ConflictError(f"transfer {transfer.reference} was received by another request")

        self.inventory.move(
            transfer.to_location_id,
            [(line.product_id, line.quantity) for line in transfer.lines],
            "transfer_in",
            transfer.reference,
            "transfer received",
            actor,
        )

        self.session.refresh(transfer)
        return transfer

    def cancel(self, transfer_id: int) -> Transfer:
        transfer = self.transfer(transfer_id)
        if transfer.status != "ready":
            raise ConflictError(
                f"transfer {transfer.reference} is {transfer.status} and cannot be cancelled"
            )
        if not self.repo.transition(transfer.id, "ready", {"status": "cancelled"}):
            raise ConflictError(f"transfer {transfer.reference} moved before it could be cancelled")
        self.session.refresh(transfer)
        return transfer

