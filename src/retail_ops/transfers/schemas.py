from datetime import datetime

from pydantic import BaseModel, Field


class TransferLineCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=1_000_000)


class TransferCreate(BaseModel):
    from_location_id: int = Field(gt=0)
    to_location_id: int = Field(gt=0)
    lines: list[TransferLineCreate] = Field(min_length=1, max_length=200)


class TransferLineRead(BaseModel):
    product_id: int
    quantity: int


class TransferRead(BaseModel):
    id: int
    reference: str
    from_location_code: str
    to_location_code: str
    status: str
    created_by: str
    created_at: datetime
    dispatched_at: datetime | None
    received_at: datetime | None
    lines: list[TransferLineRead]

