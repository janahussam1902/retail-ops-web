from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from ..core.counters import next_number
from .models import Transfer


class TransferRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_id(self, transfer_id: int) -> Transfer | None:
        return self.session.get(Transfer, transfer_id)

    def add(self, transfer: Transfer) -> Transfer:
        self.session.add(transfer)
        self.session.flush()
        return transfer

    def list(
        self, status: str | None, limit: int, allowed: frozenset[int] | None = None
    ) -> list[Transfer]:
        stmt = select(Transfer).order_by(Transfer.id.desc()).limit(limit)
        if status is not None:
            stmt = stmt.where(Transfer.status == status)
        if allowed is not None:
            stmt = stmt.where(
                or_(Transfer.from_location_id.in_(allowed), Transfer.to_location_id.in_(allowed))
            )
        return list(self.session.scalars(stmt))

    def lock(self, transfer_id: int) -> bool:
        row = self.session.execute(
            select(Transfer.id).where(Transfer.id == transfer_id).with_for_update()
        ).first()
        return row is not None

    def transition(self, transfer_id: int, expected: str, values: dict) -> bool:
        result = self.session.execute(
            update(Transfer)
            .where(Transfer.id == transfer_id, Transfer.status == expected)
            .values(**values)
        )
        return result.rowcount == 1

    def next_reference(self) -> str:
        return f"TR-{next_number(self.session, 'transfer'):06d}"

