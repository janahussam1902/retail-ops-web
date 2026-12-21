from datetime import date, datetime

from pydantic import BaseModel


class LocationSalesRead(BaseModel):
    location_id: int
    location_code: str
    location_name: str
    sales_count: int
    gross_minor: int
    cash_minor: int
    card_minor: int
    voided_count: int
    returns_count: int
    returned_minor: int
    returned_cash_minor: int
    returned_card_minor: int


class DailySalesRead(BaseModel):
    date: date
    timezone: str
    starts_at: datetime
    ends_at: datetime
    sales_count: int
    gross_minor: int
    cash_minor: int
    card_minor: int
    voided_count: int
    returns_count: int
    returned_minor: int
    returned_cash_minor: int
    returned_card_minor: int
    locations: list[LocationSalesRead]
