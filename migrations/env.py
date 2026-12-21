from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from retail_ops.analytics import models as analytics_models  # noqa: F401
from retail_ops.catalog import models as catalog_models  # noqa: F401
from retail_ops.core import models as core_models  # noqa: F401
from retail_ops.core.config import get_settings
from retail_ops.core.db import Base
from retail_ops.finance import models as finance_models  # noqa: F401
from retail_ops.fiscal import models as fiscal_models  # noqa: F401
from retail_ops.identity import models as identity_models  # noqa: F401
from retail_ops.inventory import models as inventory_models  # noqa: F401
from retail_ops.pos import models as pos_models  # noqa: F401
from retail_ops.purchasing import models as purchasing_models  # noqa: F401
from retail_ops.transfers import models as transfers_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

if not config.get_main_option("sqlalchemy.url"):
    config.set_main_option(
        "sqlalchemy.url", get_settings().database_url.replace("%", "%%")
    )

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

