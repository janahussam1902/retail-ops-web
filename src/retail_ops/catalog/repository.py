from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Location, Product, ProductPriceChange


class CatalogRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def product_by_sku(self, sku: str) -> Product | None:
        return self.session.scalar(select(Product).where(Product.sku == sku))

    def product_by_barcode(self, barcode: str) -> Product | None:
        return self.session.scalar(select(Product).where(Product.barcode == barcode))

    def product_by_id(self, product_id: int) -> Product | None:
        return self.session.get(Product, product_id)

    def products_by_id(self, product_ids: set[int]) -> dict[int, Product]:
        rows = self.session.scalars(select(Product).where(Product.id.in_(product_ids)))
        return {row.id: row for row in rows}

    def location_by_code(self, code: str) -> Location | None:
        return self.session.scalar(select(Location).where(Location.code == code))

    def location_by_id(self, location_id: int) -> Location | None:
        return self.session.get(Location, location_id)

    def add_product(self, product: Product) -> Product:
        self.session.add(product)
        self.session.flush()
        return product

    def add_location(self, location: Location) -> Location:
        self.session.add(location)
        self.session.flush()
        return location

    def list_products(self, limit: int, offset: int, only_active: bool = True) -> list[Product]:
        stmt = select(Product).order_by(Product.sku).limit(limit).offset(offset)
        if only_active:
            stmt = stmt.where(Product.is_active.is_(True))
        return list(self.session.scalars(stmt))

    def list_locations(self, only_active: bool = True) -> list[Location]:
        stmt = select(Location).order_by(Location.code)
        if only_active:
            stmt = stmt.where(Location.is_active.is_(True))
        return list(self.session.scalars(stmt))

    def add_price_change(self, change: ProductPriceChange) -> ProductPriceChange:
        self.session.add(change)
        self.session.flush()
        return change

    def price_changes(self, product_id: int) -> list[ProductPriceChange]:
        stmt = (
            select(ProductPriceChange)
            .where(ProductPriceChange.product_id == product_id)
            .order_by(ProductPriceChange.id)
        )
        return list(self.session.scalars(stmt))
