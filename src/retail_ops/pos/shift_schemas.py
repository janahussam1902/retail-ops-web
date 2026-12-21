from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class TillDeviceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    serial_number: str


class ShiftOpenRequest(BaseModel):
    location_id: int = Field(gt=0)
    opening_float_minor: int = Field(default=0, ge=0, le=100_000_000)
    device_id: int | None = Field(default=None, gt=0)


class ShiftFilters(BaseModel):
    location_id: int | None = Field(default=None, gt=0)
    status: Literal["open", "closed"] | None = None
    # with an offset, so the day is never read in the wrong timezone
    since: AwareDatetime | None = None
    limit: int = Field(default=50, ge=1, le=500)


class ShiftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location_id: int
    device_id: int | None
    cashier_email: str
    status: str
    opening_float_minor: int
    closing_count_minor: int | None
    expected_cash_minor: int | None
    variance_minor: int | None
    opened_at: datetime
    closed_at: datetime | None
    closed_by: str | None = None
    override_by: str | None = None
    override_reason: str | None = None
    override_at: datetime | None = None


class ShiftCloseRequest(BaseModel):
    closing_count_minor: int = Field(ge=0, le=2_000_000_000)
    reason: str | None = Field(default=None, max_length=255)


class ShiftCloseResult(BaseModel):
    shift: ShiftRead
    cash_sales_minor: int
    change_given_minor: int
    cash_voided_minor: int
    refunds_minor: int
    cash_returned_minor: int
    cash_in_minor: int
    cash_out_minor: int
    expected_cash_minor: int
    variance_minor: int


class CashMoveRequest(BaseModel):
    client_reference: str = Field(min_length=1, max_length=64)
    direction: Literal["in", "out"]
    amount_minor: int = Field(gt=0, le=100_000_000)
    reason: str = Field(min_length=3, max_length=255)


class CashMoveRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    shift_id: int
    client_reference: str
    amount_minor: int
    reason: str
    created_by: str
    created_at: datetime
