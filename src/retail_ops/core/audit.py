import functools
import json
from collections.abc import Callable

from pydantic import BaseModel

from .models import AuditEntry

PRIVATE = {"buyer", "password", "current_password", "new_password"}


def _details(arguments: dict[str, object], result: object) -> dict[str, object]:
    details = {key: value for key, value in arguments.items() if isinstance(value, int | str)}
    payload = arguments.get("payload")
    if isinstance(payload, BaseModel):
        details |= payload.model_dump(mode="json", exclude=PRIVATE, exclude_unset=True)
    created = getattr(result, "id", None)
    return {"id": created, **details} if created is not None else details


def transactional[**P, R](endpoint: Callable[P, R]) -> Callable[P, R]:
    """Write the audit entry and commit before the response is sent."""

    @functools.wraps(endpoint)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        result = endpoint(*args, **kwargs)
        session = kwargs["session"]
        user_email = session.info.get("user_email")
        if user_email:
            details = json.dumps(_details(kwargs, result), ensure_ascii=False)
            session.add(
                AuditEntry(user_email=user_email, action=endpoint.__name__, details=details)
            )
        session.commit()
        return result

    return wrapper
