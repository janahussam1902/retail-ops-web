import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..core.text import Code

BARCODE_PATTERN = re.compile(r"[0-9A-Za-z-]{4,64}")


def _clean_barcode(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not BARCODE_PATTERN.fullmatch(cleaned):
        raise ValueError("a barcode is 4 to 64 characters of digits, letters or hyphens")
    return cleaned


class ProductCreate(BaseModel):
    sku: Code = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    unit: str = Field(default="unit", min_length=1, max_length=16)
    price_minor: int = Field(default=0, ge=0, le=100_000_000)
    barcode: str | None = Field(default=None, min_length=4, max_length=64)
    cost_minor: int = Field(default=0, ge=0, le=100_000_000)
    category: str = Field(default="", max_length=100)

    @field_validator("barcode")
    @classmethod
    def normalise_barcode(cls, value: str | None) -> str | None:
        return _clean_barcode(value)


class ProductUpdate(BaseModel):
    sku: Code | None = Field(default=None, min_length=1, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    unit: str | None = Field(default=None, min_length=1, max_length=16)
    price_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    barcode: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None
    cost_minor: int | None = Field(default=None, ge=0, le=100_000_000)
    category: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def only_barcode_can_be_cleared(self) -> "ProductUpdate":
        for field in self.model_fields_set - {"barcode"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self

    @field_validator("barcode")
    @classmethod
    def normalise_barcode(cls, value: str | None) -> str | None:
        return _clean_barcode(value)


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: str
    name: str
    unit: str
    price_minor: int
    barcode: str | None
    is_active: bool
    cost_minor: int
    category: str


class PriceChangeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    old_price_minor: int
    new_price_minor: int
    changed_by: str
    changed_at: datetime


class LocationCreate(BaseModel):
    code: Code = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["warehouse", "branch"]


class LocationAddress(BaseModel):
    """Branch address printed on e-receipts."""

    governate: str = Field(min_length=1, max_length=100)
    region_city: str = Field(min_length=1, max_length=100)
    street: str = Field(min_length=1, max_length=200)
    building_number: str = Field(min_length=1, max_length=100)


class LocationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    kind: str
    is_active: bool
    governate: str | None
    region_city: str | None
    street: str | None
    building_number: str | None

