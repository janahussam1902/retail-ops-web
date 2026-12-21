from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class SaleLineRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=10_000)


class PaymentRequest(BaseModel):
    method: Literal["cash", "card"]
    amount_minor: int = Field(gt=0, le=100_000_000)
    terminal_reference: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def reference_is_for_cards(self) -> "PaymentRequest":
        if self.terminal_reference and self.method != "card":
            raise ValueError("a terminal reference is for card payments")
        return self


class BuyerRequest(BaseModel):
    """P person, B business, F foreigner."""

    type: Literal["P", "B", "F"] = "P"
    id: str | None = Field(default=None, min_length=1, max_length=30)
    name: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_id(self) -> "BuyerRequest":
        if self.type != "P" and not (self.id and self.name):
            raise ValueError("a business or foreign buyer needs an id and a name")
        digits = {"P": 14, "B": 9}.get(self.type)
        if self.id and digits and not (self.id.isascii() and self.id.isdigit()):
            raise ValueError("the buyer id must be digits")
        if self.id and digits and len(self.id) != digits:
            raise ValueError(f"the buyer id must be {digits} digits")
        return self


class SaleCreateRequest(BaseModel):
    shift_id: int = Field(gt=0)
    client_reference: str | None = Field(default=None, min_length=1, max_length=64)
    lines: list[SaleLineRequest] = Field(min_length=1, max_length=100)
    payments: list[PaymentRequest] = Field(min_length=1, max_length=5)
    buyer: BuyerRequest | None = None


class SaleFilters(BaseModel):
    location_id: int | None = Field(default=None, gt=0)
    shift_id: int | None = Field(default=None, gt=0)
    reference: str | None = Field(default=None, max_length=64)
    client_reference: str | None = Field(default=None, max_length=64)
    since: AwareDatetime | None = None
    before_id: int | None = Field(default=None, gt=0)
    limit: int = Field(default=50, ge=1, le=200)


class SaleVoidRequest(BaseModel):
    # a void refunds the whole sale, so a partial amount is refused, not ignored
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=255)
    refund_card_minor: int | None = Field(default=None, ge=0, le=100_000_000)


class SaleLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    quantity: int
    unit_price_minor: int
    line_total_minor: int
    net_minor: int | None
    tax_minor: int | None
    rate_bp: int | None


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    method: str
    amount_minor: int
    terminal_reference: str | None


class SaleRead(BaseModel):
    id: int
    reference: str
    client_reference: str | None
    shift_id: int
    location_id: int
    cashier_email: str
    total_minor: int
    currency: str
    change_minor: int
    voided_at: datetime | None
    voided_by: str | None
    void_reason: str | None
    refund_cash_minor: int | None
    refund_card_minor: int | None
    created_at: datetime
    lines: list[SaleLineRead]
    payments: list[PaymentRead]


class ReturnLineRequest(BaseModel):
    sale_line_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=10_000)


class ReturnRequest(BaseModel):
    client_reference: str = Field(min_length=1, max_length=64)
    shift_id: int = Field(gt=0)
    lines: list[ReturnLineRequest] = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=3, max_length=255)
    refund_card_minor: int | None = Field(default=None, ge=0, le=100_000_000)


class ReturnLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    sale_line_id: int
    quantity: int
    line_total_minor: int


class ReturnRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    client_reference: str
    sale_id: int
    shift_id: int
    total_minor: int
    refund_cash_minor: int
    refund_card_minor: int
    reason: str
    created_by: str
    created_at: datetime
    lines: list[ReturnLineRead]
