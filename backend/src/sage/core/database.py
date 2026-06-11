"""Shared PostgreSQL connection pool."""

from psycopg_pool import AsyncConnectionPool

from sage.core.settings import settings

pool = AsyncConnectionPool(
    conninfo=settings.database_url,
    min_size=settings.db_pool_min_size,
    max_size=settings.db_pool_max_size,
    kwargs={"autocommit": True},
    open=False,
)
