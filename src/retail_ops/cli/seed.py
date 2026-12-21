"""Seed users, products and locations for local development."""
import os

from sqlalchemy import select

from ..catalog.models import Location, Product
from ..catalog.service import CatalogService
from ..core.db import session_scope
from ..identity.models import User
from ..identity.service import AuthService

DEFAULT_USERS = (
    ("admin@retail-ops.local", "admin", "RETAIL_OPS_ADMIN_PASSWORD"),
    ("operator@retail-ops.local", "operator", "RETAIL_OPS_OPERATOR_PASSWORD"),
    ("viewer@retail-ops.local", "viewer", "RETAIL_OPS_VIEWER_PASSWORD"),
)

CATALOGUE = (
    ("WTR-15", "Water 1.5 L", "unit", 500),
    ("SUG-1", "Sugar 1 kg", "unit", 4250),
    ("OIL-1", "Sunflower oil 1 L", "unit", 8900),
    ("RCE-5", "Rice 5 kg", "unit", 12500),
)

LOCATIONS = (
    ("WH", "Central warehouse", "warehouse"),
    ("B1", "Branch 1", "branch"),
    ("B2", "Branch 2", "branch"),
)


def main() -> None:
    with session_scope() as session:
        auth = AuthService(session)
        catalog = CatalogService(session)
        staff = []
        for email, role, env_name in DEFAULT_USERS:
            password = os.environ.get(env_name)
            if not password or password.startswith("replace-me"):
                raise SystemExit(f"{env_name} is not set")
            if auth.repo.by_email(email) is None:
                auth.create_user(email, password, role)
                if role != "admin":
                    staff.append(email)
        for sku, name, unit, price_minor in CATALOGUE:
            if catalog.repo.product_by_sku(sku) is None:
                catalog.create_product(sku, name, unit, price_minor)
        for code, name, kind in LOCATIONS:
            if catalog.repo.location_by_code(code) is None:
                catalog.create_location(code, name, kind)
        location_ids = [catalog.repo.location_by_code(code).id for code in ("WH", "B1")]
        for email in staff:
            auth.set_locations(email, location_ids)
        users = session.scalars(select(User)).all()
        products = session.scalars(select(Product)).all()
        locations = session.scalars(select(Location)).all()
        print(
            f"seeded {len(users)} users, {len(products)} products, {len(locations)} locations"
        )


if __name__ == "__main__":
    main()

