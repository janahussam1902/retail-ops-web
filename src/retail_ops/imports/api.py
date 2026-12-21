import json
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Path, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..core.audit import transactional
from ..core.db import get_session
from ..core.errors import ValidationError
from ..core.security import Principal, require_roles
from .service import ImportService

router = APIRouter(prefix="/api/v1/imports", tags=["imports"])

# bringing in a catalogue, stock counts or history changes the books, so only admins do it
import_access = require_roles("admin")

Kind = Annotated[str, Path(pattern="^(products|stock|sales|expenses)$")]
Upload = Annotated[UploadFile, File()]


def _read(file: UploadFile) -> bytes:
    return file.file.read()


@router.post("/{kind}/preview")
@transactional
def preview_import(
    kind: Kind,
    file: Upload,
    session: Session = Depends(get_session),
    _: Principal = Depends(import_access),
) -> dict:
    return ImportService(session).preview(kind, _read(file), file.filename or "")


@router.post("/{kind}/commit")
@transactional
def commit_import(
    kind: Kind,
    file: Upload,
    location_id: Annotated[int, Form(gt=0)],
    mapping: Annotated[str, Form(max_length=4000)],
    session: Session = Depends(get_session),
    principal: Principal = Depends(import_access),
) -> dict:
    principal.check_location(location_id)
    try:
        columns = {str(k): int(v) for k, v in json.loads(mapping).items()}
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValidationError("mapping must be a JSON object of column numbers") from exc
    return ImportService(session).commit(
        kind, _read(file), file.filename or "", columns, location_id, principal.email
    )


@router.get("/{kind}/template")
def import_template(
    kind: Kind,
    session: Session = Depends(get_session),
    _: Principal = Depends(import_access),
) -> Response:
    return Response(
        ImportService(session).template(kind),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"content-disposition": f'attachment; filename="{kind}-template.xlsx"'},
    )
