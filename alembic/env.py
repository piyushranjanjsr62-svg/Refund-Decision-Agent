import os
from logging.config import fileConfig

from dotenv import load_dotenv
from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

# No sys.path hack needed here: the repo is installed as an editable package
# (`pip install -e .`, see pyproject.toml), so `common` and `services...` are
# importable the same way from any file, in any directory — Alembic, FastAPI
# apps, and Pytest alike.
load_dotenv()

# Import the shared Base *and every service's models module*. Alembic needs to see
# every table's metadata to compare against the live DB — this is the one place in the
# whole codebase where cross-service model imports are legitimate (it's a dev/ops tool,
# not application code that would violate the service-boundary principle).
from common.db import Base  # noqa: E402
from services.order_service.app import models as order_models  # noqa: E402,F401
from services.payment_service.app import models as payment_models  # noqa: E402,F401
from services.refund_api.app import models as decision_models  # noqa: E402,F401

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Override whatever's in alembic.ini with DATABASE_URL from the environment/.env —
# keeps the actual connection string out of a file that gets committed to git.
config.set_main_option("sqlalchemy.url", os.environ.get("DATABASE_URL", ""))

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
