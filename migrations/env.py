"""Run DocuRisk schema revisions on PostgreSQL."""

import os

from alembic import context
from sqlalchemy import create_engine, make_url
from sqlalchemy.engine import Connection, URL
from sqlalchemy.pool import NullPool

from docurisk.db_models import Base


def database_url() -> URL:
    value = os.getenv("DOCURISK_DATABASE_URL")
    if not value:
        raise RuntimeError("Set DOCURISK_DATABASE_URL before running Alembic")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("Use a postgresql+psycopg URL for DocuRisk migrations")
    return url


def run_on_connection(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(
        url=database_url(),
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    existing_connection = context.config.attributes.get("connection")
    if existing_connection is not None:
        run_on_connection(existing_connection)
    else:
        engine = create_engine(database_url(), poolclass=NullPool)
        try:
            with engine.connect() as connection:
                run_on_connection(connection)
        finally:
            engine.dispose()
