"""VAT on tax-inclusive prices. Amounts are in piastres."""
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ProductFiscalProfile

STANDARD_RATE_BP = 1400
REDUCED_RATE_BP = 500

# table_fixed is an amount per unit, not a rate
RATES = {
    "standard": STANDARD_RATE_BP,
    "reduced": REDUCED_RATE_BP,
    "exempt": 0,
    "zero_export": 0,
    "out_of_scope": 0,
}


def round_half_up(numerator: int, denominator: int) -> int:
    return (numerator * 2 + denominator) // (denominator * 2)


@dataclass(frozen=True)
class LineTax:
    gross_minor: int
    net_minor: int
    tax_minor: int


def line_gross(quantity_milli: int, unit_price_minor: int) -> int:
    return round_half_up(quantity_milli * unit_price_minor, 1000)


def extract(gross_minor: int, rate_bp: int | None) -> LineTax:
    if rate_bp is None or rate_bp == 0:
        return LineTax(gross_minor=gross_minor, net_minor=gross_minor, tax_minor=0)
    net = round_half_up(gross_minor * 10000, 10000 + rate_bp)
    return LineTax(gross_minor=gross_minor, net_minor=net, tax_minor=gross_minor - net)


def profiles_on(
    session: Session, product_ids: list[int], day: date
) -> dict[int, ProductFiscalProfile]:
    rows = session.scalars(
        select(ProductFiscalProfile)
        .where(
            ProductFiscalProfile.product_id.in_(product_ids),
            ProductFiscalProfile.effective_from <= day,
        )
        .order_by(ProductFiscalProfile.effective_from)
    )
    return {row.product_id: row for row in rows}


def rate_of(profile: ProductFiscalProfile | None) -> int | None:
    """Rate in basis points, None if the profile is not usable."""
    if profile is None or not profile.price_includes_tax:
        return None
    rate = RATES.get(profile.tax_treatment)
    if rate != 0 and profile.tax_treatment != "table_fixed" and profile.rate_bp is not None:
        rate = profile.rate_bp
    return None if rate and not profile.tax_type else rate
