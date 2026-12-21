from datetime import datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class ExpenseCreate(BaseModel):
    location_id: int = Field(gt=0)
    category: str = Field(min_length=1, max_length=100)
    amount_minor: int = Field(gt=0, le=1_000_000_000)
    note: str | None = Field(default=None, max_length=255)
    spent_at: AwareDatetime | None = None


class ExpenseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location_id: int
    category: str
    amount_minor: int
    note: str | None
    spent_at: datetime
    created_by: str
