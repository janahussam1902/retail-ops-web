from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..catalog.service import CatalogService
from ..core.config import get_settings
from ..core.errors import ConflictError, NotFoundError, ValidationError
from .models import FiscalDocument, PosDevice, ProductFiscalProfile


class FiscalService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.catalog = CatalogService(session)

    def add_device(self, values: dict) -> PosDevice:
        location = self.catalog.require_location(values["location_id"])
        if location.kind != "branch":
            raise ValidationError(f"location {location.code} is not a branch")
        device = PosDevice(**values)
        self.session.add(device)
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(f"device {values['serial_number']} already exists") from exc
        return device

    def devices(self, location_id: int | None) -> list[PosDevice]:
        stmt = select(PosDevice).order_by(PosDevice.id)
        if location_id is not None:
            stmt = stmt.where(PosDevice.location_id == location_id)
        return list(self.session.scalars(stmt))

    def set_device_status(self, device_id: int, status: str) -> PosDevice:
        device = self.session.get(
            PosDevice, device_id, with_for_update=True, populate_existing=True
        )
        if device is None:
            raise NotFoundError(f"device {device_id} does not exist")
        device.status = status
        self.session.flush()
        return device

    def profiles(self, product_id: int) -> list[ProductFiscalProfile]:
        self.catalog.require_product(product_id, active=False)
        return list(
            self.session.scalars(
                select(ProductFiscalProfile)
                .where(ProductFiscalProfile.product_id == product_id)
                .order_by(ProductFiscalProfile.effective_from)
            )
        )

    def set_profile(self, product_id: int, values: dict) -> ProductFiscalProfile:
        """Add the profile, or replace the one that starts on the same day."""
        self.catalog.require_product(product_id, active=False)
        today = datetime.now(ZoneInfo(get_settings().business_timezone)).date()
        day = values.pop("effective_from") or today
        if day < today:
            raise ValidationError("a tax profile cannot start in the past")
        profile = self.session.scalar(
            select(ProductFiscalProfile).where(
                ProductFiscalProfile.product_id == product_id,
                ProductFiscalProfile.effective_from == day,
            )
        )
        if profile is None:
            profile = ProductFiscalProfile(product_id=product_id, effective_from=day)
            self.session.add(profile)
        for name, value in values.items():
            setattr(profile, name, value)
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError("the tax profile was changed by another request") from exc
        return profile

    def documents(
        self, state: str | None, sale_id: int | None, limit: int
    ) -> list[FiscalDocument]:
        stmt = select(FiscalDocument).order_by(FiscalDocument.id.desc()).limit(limit)
        if state is not None:
            stmt = stmt.where(FiscalDocument.state == state)
        if sale_id is not None:
            stmt = stmt.where(FiscalDocument.sale_id == sale_id)
        return list(self.session.scalars(stmt))
