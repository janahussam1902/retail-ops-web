from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=8000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=40)
    lang: Literal["ar", "en"] = "ar"
    location_id: int | None = Field(default=None, gt=0)


class Recommendation(BaseModel):
    id: str = Field(max_length=64)
    kind: str = Field(max_length=32)
    title: str = Field(max_length=500)
    why: str = Field(max_length=2000)
    action: str = Field(max_length=2000)
    impact: int = Field(ge=0)
    confidence: float = Field(ge=0, le=1)
    priority: float = 0
    link: dict | None = None


class RecommendRequest(BaseModel):
    start: date = Field(alias="from")
    end: date = Field(alias="to")
    lang: Literal["ar", "en"] = "ar"
    location_id: int | None = Field(default=None, gt=0)
    local: list[Recommendation] = Field(default_factory=list, max_length=30)


class AiStatus(BaseModel):
    configured: bool
    model: str
