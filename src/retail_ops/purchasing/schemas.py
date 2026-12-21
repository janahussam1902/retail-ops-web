from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from ..core.text import Code


class SupplierCreate(BaseModel):
    code: Code = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    email: str | None = Field(default=None, max_length=320)


class SupplierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    email: str | None
    is_active: bool


class OrderLineCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=1_000_000)
    unit_cost_minor: int = Field(default=0, ge=0, le=100_000_000)


class OrderCreate(BaseModel):
    supplier_id: int = Field(gt=0)
    location_id: int = Field(gt=0)
    lines: list[OrderLineCreate] = Field(min_length=1, max_length=200)


class OrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    quantity_ordered: int
    quantity_received: int
    unit_cost_minor: int


class OrderRead(BaseModel):
    id: int
    reference: str
    supplier_code: str
    location_id: int
    status: str
    created_by: str
    created_at: datetime
    closed_by: str | None
    close_reason: str | None
    lines: list[OrderLineRead]


class OrderCloseRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class ReceiptLineRequest(BaseModel):
    order_line_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=1_000_000)


class ReceiptRequest(BaseModel):
    client_reference: str = Field(min_length=1, max_length=64)
    lines: list[ReceiptLineRequest] = Field(min_length=1, max_length=200)


class ReceiptRead(BaseModel):
    reference: str
    order_reference: str
    order_status: str
    received_lines: list[ReceiptLineRequest]

