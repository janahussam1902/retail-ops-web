from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from ..analytics.periods import zone
from ..analytics.service import AnalyticsService
from ..core.audit import transactional
from ..core.db import get_session
from ..core.errors import ForbiddenError
from ..core.security import Principal, require_roles
from .agent import Assistant
from .agent import transcribe as transcribe_audio
from .gemini import GeminiClient
from .schemas import AiStatus, ChatRequest, RecommendRequest
from .tools import ToolBox

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])

read_access = require_roles("admin", "operator", "viewer")


def client() -> GeminiClient:
    return GeminiClient()


def _locations(session: Session, principal: Principal, location_id: int | None) -> list[int]:
    if location_id is not None:
        principal.check_location(location_id)
    locations = AnalyticsService(session).branches(location_id, principal.location_ids)
    if not locations:
        raise ForbiddenError("no branch to read")
    return locations


@router.get("/status", response_model=AiStatus)
def ai_status(_: Principal = Depends(read_access)) -> AiStatus:
    return AiStatus(configured=GeminiClient.configured(), model=GeminiClient.model())


# every request is logged with who asked; the text itself stays out of the audit log
@router.post("/chat")
@transactional
def chat(
    body: ChatRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
    gemini: GeminiClient = Depends(client),
) -> dict:
    tools = ToolBox(session, _locations(session, principal, body.location_id))
    assistant = Assistant(gemini, tools, datetime.now(zone()))
    return assistant.chat([t.model_dump() for t in body.history], body.message, body.lang)


@router.post("/recommend")
@transactional
def recommend(
    body: RecommendRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
    gemini: GeminiClient = Depends(client),
) -> list[dict]:
    locations = _locations(session, principal, body.location_id)
    dataset = AnalyticsService(session).dataset(body.start, body.end, locations)
    assistant = Assistant(gemini, ToolBox(session, locations), datetime.now(zone()))
    return assistant.recommend(dataset, [r.model_dump() for r in body.local], body.lang)


@router.post("/transcribe")
@transactional
def transcribe(
    file: Annotated[UploadFile, File()],
    lang: str = Form(default="ar", pattern="^(ar|en)$"),
    session: Session = Depends(get_session),
    _: Principal = Depends(read_access),
    gemini: GeminiClient = Depends(client),
) -> dict:
    mime = (file.content_type or "audio/webm").split(";")[0]
    return {"text": transcribe_audio(gemini, file.file.read(), mime, lang)}
