from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_SECRET = "change-me-in-every-environment"
PUBLISHED_SECRETS = (PLACEHOLDER_SECRET, "replace-with-a-32-byte-random-value")
LOCAL_ENVIRONMENTS = ("local", "development", "test")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RETAIL_OPS_", env_file=".env", extra="ignore")

    environment: str = "production"
    database_url: str = "postgresql+psycopg://retail_ops:retail_ops@localhost:5432/retail_ops"
    jwt_secret: str = PLACEHOLDER_SECRET
    jwt_algorithm: str = "HS256"
    jwt_ttl_minutes: int = 60
    log_level: str = "INFO"
    business_timezone: str = "Africa/Cairo"
    # shadow: sell without a registered device; required: no document, no sale
    fiscal_mode: Literal["shadow", "required"] = "shadow"
    seller_rin: str = ""
    seller_name: str = ""
    seller_activity_code: str = ""
    eta_environment: Literal["off", "preprod", "production"] = "off"
    # JSON file: {"device serial": {"client_id": "", "client_secret": "", "preshared_key": ""}}
    eta_credentials_file: str = ""
    sql_echo: bool = False
    # the assistant and the deeper analysis; empty keeps them off and the screens work on their own
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"

    @model_validator(mode="after")
    def _require_seller(self) -> "Settings":
        seller = (self.seller_rin, self.seller_name, self.seller_activity_code)
        if (self.fiscal_mode == "required" or self.eta_environment != "off") and not all(seller):
            raise ValueError(
                "RETAIL_OPS_SELLER_RIN, RETAIL_OPS_SELLER_NAME and "
                "RETAIL_OPS_SELLER_ACTIVITY_CODE are needed when "
                "RETAIL_OPS_FISCAL_MODE is required or RETAIL_OPS_ETA_ENVIRONMENT is on"
            )
        return self

    @model_validator(mode="after")
    def _require_a_real_secret(self) -> "Settings":
        if not self.jwt_secret:
            raise ValueError("RETAIL_OPS_JWT_SECRET is empty")
        if self.environment in LOCAL_ENVIRONMENTS:
            return self
        if self.jwt_secret in PUBLISHED_SECRETS or len(self.jwt_secret) < 32:
            raise ValueError(
                "RETAIL_OPS_JWT_SECRET must hold at least 32 characters of its own outside "
                f"{', '.join(LOCAL_ENVIRONMENTS)}; the default is published in this repository"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

