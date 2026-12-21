import pathlib

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy import text as sa_text

from retail_ops.core.config import PLACEHOLDER_SECRET, Settings

ROOT = pathlib.Path(__file__).resolve().parents[4]


def test_default_environment(monkeypatch):
    monkeypatch.delenv("RETAIL_OPS_ENVIRONMENT", raising=False)
    assert Settings(jwt_secret="x" * 40).environment == "production"


def test_default_secret_refused(monkeypatch):
    monkeypatch.delenv("RETAIL_OPS_ENVIRONMENT", raising=False)
    with pytest.raises(ValueError):
        Settings(jwt_secret=PLACEHOLDER_SECRET)


def test_short_secret_refused(monkeypatch):
    monkeypatch.delenv("RETAIL_OPS_ENVIRONMENT", raising=False)
    with pytest.raises(ValueError):
        Settings(jwt_secret="short")


def test_local_allows_default_secret():
    settings = Settings(environment="local", jwt_secret=PLACEHOLDER_SECRET)
    assert settings.environment == "local"


def test_migrations_match_models(tmp_path):
    from retail_ops.catalog import models as catalog_models  # noqa: F401
    from retail_ops.core import models as core_models  # noqa: F401
    from retail_ops.core.db import Base
    from retail_ops.fiscal import models as fiscal_models  # noqa: F401
    from retail_ops.identity import models as identity_models  # noqa: F401
    from retail_ops.inventory import models as inventory_models  # noqa: F401
    from retail_ops.pos import models as pos_models  # noqa: F401
    from retail_ops.purchasing import models as purchasing_models  # noqa: F401
    from retail_ops.transfers import models as transfers_models  # noqa: F401

    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    engine = create_engine(url)
    inspector = inspect(engine)
    migrated = set(inspector.get_table_names()) - {"alembic_version"}
    declared = set(Base.metadata.tables)

    assert migrated == declared, {
        "missing from the migrations": sorted(declared - migrated),
        "in the migrations but not the models": sorted(migrated - declared),
    }

    for name, table in Base.metadata.tables.items():
        columns = {column["name"] for column in inspector.get_columns(name)}
        assert columns == {column.name for column in table.columns}, name


@pytest.mark.skipif(
    not __import__("os").environ.get("RETAIL_OPS_TEST_DATABASE_URL"),
    reason="autogenerate compares real DDL, so it needs PostgreSQL",
)
def test_alembic_check(tmp_path):
    from retail_ops.catalog import models as catalog_models  # noqa: F401
    from retail_ops.core import models as core_models  # noqa: F401
    from retail_ops.core.db import Base
    from retail_ops.fiscal import models as fiscal_models  # noqa: F401
    from retail_ops.identity import models as identity_models  # noqa: F401
    from retail_ops.inventory import models as inventory_models  # noqa: F401
    from retail_ops.pos import models as pos_models  # noqa: F401
    from retail_ops.purchasing import models as purchasing_models  # noqa: F401
    from retail_ops.transfers import models as transfers_models  # noqa: F401

    url = __import__("os").environ["RETAIL_OPS_TEST_DATABASE_URL"]
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    # start from an empty database
    scratch = create_engine(url)
    Base.metadata.drop_all(bind=scratch)
    with scratch.begin() as connection:
        connection.execute(sa_text("DROP TABLE IF EXISTS alembic_version"))
    scratch.dispose()
    command.upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.check(config)


@pytest.mark.parametrize("environment, status", [("local", 200), ("production", 404)])
def test_docs_are_local_only(monkeypatch, environment, status):
    from fastapi.testclient import TestClient

    from retail_ops import app

    settings = Settings(environment=environment, jwt_secret="x" * 40)
    monkeypatch.setattr(app, "get_settings", lambda: settings)
    client = TestClient(app.create_app())
    assert {client.get(path).status_code for path in ("/docs", "/redoc", "/openapi.json")} == {
        status
    }


def test_eta_needs_the_seller():
    with pytest.raises(ValueError, match="SELLER_RIN"):
        Settings(environment="test", eta_environment="preprod")
