from sqlalchemy import DateTime, bindparam, func, literal, select, text, union_all
from sqlalchemy.orm import Session, lazyload

from ..core.newest import newest_ids
from .models import StockLevel, StockMovement, utcnow

_CREATE_ROW = text(
    "insert into stock_levels (location_id, product_id, quantity, updated_at) "
    "values (:location_id, :product_id, 0, :now) "
    "on conflict (location_id, product_id) do nothing"
).bindparams(bindparam("now", type_=DateTime(timezone=True)))


class InventoryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def stock_row(self, location_id: int, product_id: int) -> StockLevel | None:
        return self.session.scalar(
            select(StockLevel).where(
                StockLevel.location_id == location_id, StockLevel.product_id == product_id
            )
        )

    def lock_statement(self, location_id: int, product_ids: list[int]):
        # lazyload: PostgreSQL does not allow FOR UPDATE on an outer join
        # populate_existing: read the quantity again after the lock
        # order_by: every request locks in the same order, so they cannot deadlock
        return (
            select(StockLevel)
            .where(StockLevel.location_id == location_id, StockLevel.product_id.in_(product_ids))
            .order_by(StockLevel.product_id)
            .options(lazyload(StockLevel.location), lazyload(StockLevel.product))
            .with_for_update(of=StockLevel)
            .execution_options(populate_existing=True)
        )

    def lock_stock(self, location_id: int, product_ids: list[int]) -> dict[int, StockLevel]:
        rows = self.session.scalars(self.lock_statement(location_id, product_ids))
        return {row.product_id: row for row in rows}

    def create_missing_rows(self, location_id: int, product_ids: list[int]) -> None:
        present = set(
            self.session.scalars(
                select(StockLevel.product_id).where(
                    StockLevel.location_id == location_id, StockLevel.product_id.in_(product_ids)
                )
            )
        )
        missing = sorted(set(product_ids) - present)
        if missing:
            self.session.execute(
                _CREATE_ROW,
                [
                    {"location_id": location_id, "product_id": product_id, "now": utcnow()}
                    for product_id in missing
                ],
            )

    def stock_query(
        self,
        location_id: int | None,
        product_id: int | None,
        limit: int,
        offset: int,
        allowed: frozenset[int] | None = None,
    ) -> list[StockLevel]:
        stmt = (
            select(StockLevel)
            .order_by(StockLevel.location_id, StockLevel.product_id)
            .limit(limit)
            .offset(offset)
        )
        if location_id is not None:
            stmt = stmt.where(StockLevel.location_id == location_id)
        if product_id is not None:
            stmt = stmt.where(StockLevel.product_id == product_id)
        if allowed is not None:
            stmt = stmt.where(StockLevel.location_id.in_(allowed))
        return list(self.session.scalars(stmt))

    def movement_by_client_reference(
        self, location_id: int, product_id: int, client_reference: str
    ) -> StockMovement | None:
        return self.session.scalar(
            select(StockMovement).where(
                StockMovement.location_id == location_id,
                StockMovement.product_id == product_id,
                StockMovement.client_reference == client_reference,
            )
        )

    def ledger_and_balance(self, location_id: int | None) -> list[tuple[int, int, int, int]]:
        # one statement, so a sale cannot commit between the two sides
        moves = select(
            StockMovement.location_id,
            StockMovement.product_id,
            StockMovement.quantity_delta.label("ledger"),
            literal(0).label("balance"),
        )
        levels = select(
            StockLevel.location_id, StockLevel.product_id, literal(0), StockLevel.quantity
        )
        if location_id is not None:
            moves = moves.where(StockMovement.location_id == location_id)
            levels = levels.where(StockLevel.location_id == location_id)
        both = union_all(moves, levels).subquery()
        key = (both.c.location_id, both.c.product_id)
        rows = self.session.execute(
            select(*key, func.sum(both.c.ledger), func.sum(both.c.balance))
            .group_by(*key)
            .order_by(*key)
        )
        return [(row[0], row[1], int(row[2]), int(row[3])) for row in rows]

    def movements(
        self,
        location_id: int | None,
        product_id: int | None,
        limit: int,
        allowed: frozenset[int] | None = None,
    ) -> list[StockMovement]:
        conditions = []
        if location_id is not None:
            conditions.append(StockMovement.location_id == location_id)
        if product_id is not None:
            conditions.append(StockMovement.product_id == product_id)
        stmt = select(StockMovement).order_by(StockMovement.id.desc()).limit(limit)
        if allowed is None:
            return list(self.session.scalars(stmt.where(*conditions)))
        if not allowed:
            return []
        newest = newest_ids(StockMovement, allowed, limit, conditions)
        return list(self.session.scalars(stmt.where(StockMovement.id.in_(newest))))

