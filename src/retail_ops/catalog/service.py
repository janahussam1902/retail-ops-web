from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.errors import ConflictError, NotFoundError, ValidationError
from .models import Location, Product, ProductPriceChange
from .repository import CatalogRepository


class CatalogService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repo = CatalogRepository(session)

    def create_product(
        self,
        sku: str,
        name: str,
        unit: str,
        price_minor: int = 0,
        barcode: str | None = None,
        cost_minor: int = 0,
        category: str = "",
    ) -> Product:
        if self.repo.product_by_sku(sku):
            raise ConflictError(f"product {sku} already exists")
        if barcode is not None and self.repo.product_by_barcode(barcode):
            raise ConflictError(f"barcode {barcode} is already on another product")
        try:
            return self.repo.add_product(
                Product(
                    sku=sku,
                    name=name,
                    unit=unit,
                    price_minor=price_minor,
                    barcode=barcode,
                    cost_minor=cost_minor,
                    category=category.strip(),
                )
            )
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(f"product {sku} already exists") from exc

    def create_location(self, code: str, name: str, kind: str) -> Location:
        if self.repo.location_by_code(code):
            raise ConflictError(f"location {code} already exists")
        if kind not in ("warehouse", "branch"):
            raise ValidationError("kind must be warehouse or branch")
        try:
            return self.repo.add_location(Location(code=code, name=name, kind=kind))
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(f"location {code} already exists") from exc

    def set_address(self, location_id: int, address: dict) -> Location:
        location = self.require_location(location_id)
        for field, value in address.items():
            setattr(location, field, value)
        self.session.flush()
        return location

    def require_product(self, product_id: int, active: bool = True) -> Product:
        product = self.repo.product_by_id(product_id)
        if product is None:
            raise NotFoundError(f"product {product_id} does not exist")
        if active and not product.is_active:
            raise ConflictError(f"product {product.sku} is not active")
        return product

    def require_products(self, product_ids: list[int]) -> dict[int, Product]:
        products = self.repo.products_by_id(set(product_ids))
        for product_id in product_ids:
            product = products.get(product_id)
            if product is None:
                raise NotFoundError(f"product {product_id} does not exist")
            if not product.is_active:
                raise ConflictError(f"product {product.sku} is not active")
        return products

    def require_location(self, location_id: int) -> Location:
        location = self.repo.location_by_id(location_id)
        if location is None:
            raise NotFoundError(f"location {location_id} does not exist")
        if not location.is_active:
            raise ConflictError(f"location {location.code} is not active")
        return location

    def update_product(self, product_id: int, changes: dict, actor: str) -> Product:
        product = self.repo.product_by_id(product_id)
        if product is None:
            raise NotFoundError(f"product {product_id} does not exist")
        sku = changes.get("sku")
        if sku is not None and sku != product.sku:
            owner = self.repo.product_by_sku(sku)
            if owner is not None and owner.id != product.id:
                raise ConflictError(f"product {sku} already exists")
        barcode = changes.get("barcode")
        if barcode:
            owner = self.repo.product_by_barcode(barcode)
            if owner is not None and owner.id != product.id:
                raise ConflictError(f"barcode {barcode} is already on another product")
        new_price = changes.get("price_minor")
        if new_price is not None and new_price != product.price_minor:
            self.repo.add_price_change(
                ProductPriceChange(
                    product_id=product.id,
                    old_price_minor=product.price_minor,
                    new_price_minor=new_price,
                    changed_by=actor,
                )
            )
        if "category" in changes:
            changes = {**changes, "category": changes["category"].strip()}
        fields = ("sku", "name", "unit", "price_minor", "barcode", "is_active", "cost_minor", "category")
        for field in fields:
            if field in changes:
                setattr(product, field, changes[field])
        self.session.flush()
        return product

    def price_changes(self, product_id: int) -> list[ProductPriceChange]:
        if self.repo.product_by_id(product_id) is None:
            raise NotFoundError(f"product {product_id} does not exist")
        return self.repo.price_changes(product_id)

    def require_product_by_barcode(self, barcode: str) -> Product:
        product = self.repo.product_by_barcode(barcode.strip())
        if product is None:
            raise NotFoundError(f"no product carries barcode {barcode}")
        return product

    def product_for_sale_by_barcode(self, barcode: str) -> Product:
        product = self.require_product_by_barcode(barcode)
        if not product.is_active:
            raise ConflictError(f"product {product.sku} is not active")
        return product

    def products(self, limit: int, offset: int) -> list[Product]:
        return self.repo.list_products(limit, offset)

    def locations(self) -> list[Location]:
        return self.repo.list_locations()

