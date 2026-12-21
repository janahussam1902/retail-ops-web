from sqlalchemy import ColumnElement, CompoundSelect, select, union_all

from .db import Base


def newest_ids(
    model: type[Base], allowed: frozenset[int], limit: int, conditions: list[ColumnElement[bool]]
) -> CompoundSelect:
    """Newest ids of every allowed location.

    One index read per location, a plain IN walks the whole table when the locations are quiet.
    """
    parts = [
        select(model.id)
        .where(model.location_id == location_id, *conditions)
        .order_by(model.id.desc())
        .limit(limit)
        .subquery()
        for location_id in sorted(allowed)
    ]
    return union_all(*(select(part.c.id) for part in parts))
