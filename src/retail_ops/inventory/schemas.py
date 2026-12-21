from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StockMoveRequest(BaseModel):
    location_id: int = Field(gt=0)
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=1_000_000)
    client_reference: str = Field(min_length=1, max_length=64)
    note: str = Field(min_length=3, max_length=255)
    reference: str | None = Field(default=None, max_length=64)


class StockAdjustRequest(BaseModel):
    location_id: int = Field(gt=0)
    product_id: int = Field(gt=0)
    quantity_delta: int = Field(ge=-1_000_000, le=1_000_000)
    client_reference: str = Field(min_length=1, max_length=64)
    note: str = Field(min_length=3, max_length=255)
    reference: str | None = Field(default=None, max_length=64)


class StockLevelRead(BaseModel):
    location_id: int
    location_code: str
    product_id: int
    sku: str
    quantity: int
    updated_at: datetime


class MovementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location_id: int
    product_id: int
    quantity_delta: int
    reason: str
    reference: str | None
    note: str | None
    created_by: str
    created_at: datetime


class ReconciliationRow(BaseModel):
    location_id: int
    product_id: int
    ledger_quantity: int
    balance_quantity: int


class ReconciliationRead(BaseModel):
    checked: int
    discrepancies: list[ReconciliationRow]


class MovementResult(BaseModel):
    movement: MovementRead
    stock: StockLevelRead

