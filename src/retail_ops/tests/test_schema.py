import pathlib

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

ROOT = pathlib.Path(__file__).resolve().parents[3]


def load_models():
    from retail_ops.analytics import models as analytics_models  # noqa: F401
    from retail_ops.catalog import models as catalog_models  # noqa: F401
    from retail_ops.core import models as core_models  # noqa: F401
    from retail_ops.core.db import Base
    from retail_ops.finance import models as finance_models  # noqa: F401
    from retail_ops.fiscal import models as fiscal_models  # noqa: F401
    from retail_ops.identity import models as identity_models  # noqa: F401
    from retail_ops.inventory import models as inventory_models  # noqa: F401
    from retail_ops.pos import models as pos_models  # noqa: F401
    from retail_ops.purchasing import models as purchasing_models  # noqa: F401
    from retail_ops.transfers import models as transfers_models  # noqa: F401

    return Base


def declared_names(base):
    indexes = {index.name for table in base.metadata.tables.values() for index in table.indexes}
    uniques = {
        constraint.name
        for table in base.metadata.tables.values()
        for constraint in table.constraints
        if constraint.__class__.__name__ == "UniqueConstraint" and constraint.name
    }
    return indexes, uniques


def migrated_engine(tmp_path):
    url = f"sqlite:///{tmp_path / 'schema.db'}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    return create_engine(url)


def test_indexes_match_models(tmp_path):
    base = load_models()
    declared, _ = declared_names(base)

    engine = migrated_engine(tmp_path)
    present = {
        index["name"]
        for table in inspect(engine).get_table_names()
        if table != "alembic_version"
        for index in inspect(engine).get_indexes(table)
        if index["name"]
    }

    assert present == declared, {
        "declared but not created": sorted(declared - present),
        "created but not declared": sorted(present - declared),
    }


def test_unique_constraints_match_models(tmp_path):
    base = load_models()
    _, declared = declared_names(base)

    engine = migrated_engine(tmp_path)
    inspector = inspect(engine)
    present = {
        constraint["name"]
        for table in inspector.get_table_names()
        if table != "alembic_version"
        for constraint in inspector.get_unique_constraints(table)
        if constraint.get("name")
    }

    assert present == declared, {
        "declared but not created": sorted(declared - present),
        "created but not declared": sorted(present - declared),
    }
