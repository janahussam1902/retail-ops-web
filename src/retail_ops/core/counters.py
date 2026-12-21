from sqlalchemy import text
from sqlalchemy.orm import Session

_NEXT = text(
    "insert into document_counters (scope, kind, value) values (:scope, :kind, 1) "
    "on conflict (scope, kind) do update set value = document_counters.value + 1 "
    "returning value"
)


def next_number(session: Session, kind: str, scope: str = "") -> int:
    """Next number in a document series. Locks the counter row."""
    return int(session.execute(_NEXT, {"scope": scope, "kind": kind}).scalar_one())
