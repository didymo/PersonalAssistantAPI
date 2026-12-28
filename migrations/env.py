"""Runs migrations as <profile>_migrate in <profile>_db."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import Settings
from app.database import database_url

if context.is_offline_mode():
    raise RuntimeError("Offline mode (--sql) is not supported")

if context.config.config_file_name:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)

settings = Settings()
engine = create_engine(
    database_url(settings, "migrate"), poolclass=pool.NullPool
)

with engine.connect() as connection:
    context.configure(
        connection=connection, version_table_schema=settings.db_schema
    )
    with context.begin_transaction():
        context.run_migrations()
