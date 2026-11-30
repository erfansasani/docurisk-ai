"""Integration checks against an isolated schema in a disposable PostgreSQL database."""

import os
from pathlib import Path
from uuid import uuid4

import pytest


pytestmark = pytest.mark.postgres_integration
ROOT = Path(__file__).resolve().parents[1]
TABLES = {"workspaces", "documents", "pages", "blocks"}


@pytest.fixture
def database():
    from alembic.config import Config
    from sqlalchemy import create_engine, make_url, text

    database_url = os.getenv("DOCURISK_TEST_DATABASE_URL")
    if not database_url or make_url(database_url).drivername != "postgresql+psycopg":
        pytest.fail("Set DOCURISK_TEST_DATABASE_URL to a disposable postgresql+psycopg database")

    # This identifier is generated locally and contains only ASCII letters and hex digits.
    schema = f"dr02_test_{uuid4().hex}"
    admin = create_engine(database_url)
    engine = None
    try:
        with admin.begin() as connection:
            connection.execute(text(f"CREATE SCHEMA {schema}"))
        engine = create_engine(database_url, connect_args={"options": f"-csearch_path={schema}"})
        config = Config(str(ROOT / "alembic.ini"))
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            yield config, connection
    finally:
        if engine is not None:
            engine.dispose()
        with admin.begin() as connection:
            connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        admin.dispose()


def test_migration_round_trip(database):
    from alembic import command
    from sqlalchemy import inspect

    config, connection = database
    command.upgrade(config, "head")
    assert set(inspect(connection).get_table_names()) == TABLES | {"alembic_version"}
    command.check(config)
    connection.rollback()

    command.downgrade(config, "base")
    assert set(inspect(connection).get_table_names()).isdisjoint(TABLES)
    connection.rollback()

    command.upgrade(config, "head")
    assert set(inspect(connection).get_table_names()) == TABLES | {"alembic_version"}


def test_block_cannot_reference_another_document_and_deletes_cascade(database):
    from alembic import command
    from sqlalchemy import delete, insert, select
    from sqlalchemy.exc import IntegrityError

    from docurisk.db_models import Block, Document, Page, Workspace

    config, connection = database
    command.upgrade(config, "head")
    workspace_id, first_id, second_id = uuid4(), uuid4(), uuid4()
    connection.execute(insert(Workspace), {"id": workspace_id, "name": "Synthetic workspace"})
    connection.execute(
        insert(Document),
        [
            {
                "id": first_id,
                "workspace_id": workspace_id,
                "storage_key": "synthetic/first.pdf",
                "sha256": "a" * 64,
            },
            {
                "id": second_id,
                "workspace_id": workspace_id,
                "storage_key": "synthetic/second.pdf",
                "sha256": "b" * 64,
            },
        ],
    )
    connection.execute(
        insert(Page),
        [
            {"document_id": first_id, "page_number": 1, "text": "First", "markdown": "First"},
            {"document_id": second_id, "page_number": 2, "text": "Second", "markdown": "Second"},
        ],
    )
    blocks = [
        {
            "document_id": document_id,
            "page_number": page_number,
            "block_number": 1,
            "kind": "paragraph",
            "source_text": source_text,
        }
        for document_id, page_number, source_text in [
            (first_id, 1, "First"),
            (second_id, 2, "Second"),
        ]
    ]
    connection.execute(insert(Block), blocks)

    with pytest.raises(IntegrityError) as error, connection.begin_nested():
        connection.execute(insert(Block), dict(blocks[0], page_number=2))
    assert error.value.orig.diag.constraint_name == "fk_blocks_page"

    connection.execute(delete(Document).where(Document.id == first_id))
    assert connection.execute(select(Page.document_id)).scalars().all() == [second_id]
    assert connection.execute(select(Block.document_id)).scalars().all() == [second_id]
    assert connection.execute(select(Workspace.id)).scalars().all() == [workspace_id]
