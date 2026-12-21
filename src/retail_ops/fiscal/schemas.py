from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TAXED = ("standard", "reduced", "table_percentage")


class DeviceCreate(BaseModel):
    location_id: int = Field(gt=0)
    serial_number: str = Field(min_length=1, max_length=100)
    os_version: str = Field(default="", max_length=50)
    model_framework: str = Field(default="", max_length=10)


class DeviceUpdate(BaseModel):
    status: Literal["active", "retired"]


class DeviceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    location_id: int
    serial_number: str
    os_version: str
    model_framework: str
    status: str
    last_issued_at: datetime | None


class ProfileRequest(BaseModel):
    """Tax of a product whose price includes the tax."""

    effective_from: date | None = None
    tax_treatment: Literal[
        "standard", "reduced", "table_percentage", "exempt", "zero_export", "out_of_scope"
    ]
    tax_type: str | None = Field(default=None, min_length=1, max_length=4)
    tax_subtype: str | None = Field(default=None, min_length=1, max_length=8)
    rate_bp: int | None = Field(default=None, ge=0, le=10_000)
    item_type: Literal["EGS", "GS1"] = "EGS"
    item_code: str = Field(min_length=1, max_length=100)
    unit_type: str = Field(default="EA", min_length=1, max_length=30)

    @model_validator(mode="after")
    def check_tax(self) -> "ProfileRequest":
        if (self.tax_type is None) != (self.tax_subtype is None):
            raise ValueError("tax_type and tax_subtype go together")
        if self.tax_treatment in TAXED and self.tax_type is None:
            raise ValueError(f"{self.tax_treatment} needs a tax_type and a tax_subtype")
        if self.tax_treatment == "table_percentage" and self.rate_bp is None:
            raise ValueError("table_percentage needs a rate_bp")
        if self.tax_treatment not in TAXED and self.rate_bp:
            raise ValueError(f"{self.tax_treatment} has no rate")
        return self


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    product_id: int
    effective_from: date
    tax_treatment: str
    tax_type: str | None
    tax_subtype: str | None
    rate_bp: int | None
    item_type: str
    item_code: str
    unit_type: str


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sale_id: int
    return_id: int | None
    kind: str
    device_id: int
    uuid: str
    state: str
    attempts: int
    last_error: str | None
    created_at: datetime
    submitted_at: datetime | None
