"""Alembic environment configuration."""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import make_url

from sage.core.settings import settings

config = context.config
# The runtime installs psycopg 3, while SQLAlchemy's plain postgresql:// URL
# selects psycopg2. Keep the same credentials but select the installed driver.
migration_url = make_url(settings.database_url).set(drivername="postgresql+psycopg")
config.set_main_option(
    "sqlalchemy.url", migration_url.render_as_string(hide_password=False).replace("%", "%%")
)

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Runtime persistence uses explicit parameterized SQL. Migrations are reviewed
# hand-written schema changes, so there is no duplicate ORM metadata to drift.
target_metadata = None


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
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
    """Run migrations in 'online' mode."""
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
