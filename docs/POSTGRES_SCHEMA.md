# PostgreSQL development schema

The first increment of [DR-02](https://github.com/erfansasani/docurisk-ai/issues/2), with the PostgreSQL prerequisite from [DR-01](https://github.com/erfansasani/docurisk-ai/issues/1), adds Alembic migrations for workspaces, documents, pages, and blocks. The existing alpha API continues to use SQLite. This migration initializes a separate database and does not import existing documents.

From the repository root in Bash, choose a local hexadecimal password and reuse it for the same Docker volume. The example generates one for the first session.

~~~bash
python -m pip install -e '.[test,postgres]'
export DOCURISK_POSTGRES_PASSWORD="$(python -c 'import secrets; print(secrets.token_hex(24))')"
docker compose -f compose.postgres.yml up -d --wait
export DOCURISK_DATABASE_URL="postgresql+psycopg://docurisk:${DOCURISK_POSTGRES_PASSWORD}@127.0.0.1:${DOCURISK_POSTGRES_PORT:-5433}/docurisk"
python -m alembic upgrade head
python -m alembic current
~~~

The test command creates and removes its own temporary schemas. Use a disposable local database, not a shared deployment.

~~~bash
DOCURISK_TEST_DATABASE_URL="$DOCURISK_DATABASE_URL" \
  python -m pytest -q -o addopts='' tests/test_postgres_migrations.py
docker compose -f compose.postgres.yml down
~~~

`python -m alembic downgrade base` drops the four application tables and their contents from the configured PostgreSQL database. Use it with disposable development data. Compose `down` retains the named volume.

## Schema decisions

- A page is identified by its document and one-based page number. A block references both parts of that key, so a page number from another document cannot satisfy the reference.
- Deleting a document cascades to its pages and blocks. A workspace with documents cannot be deleted until its documents have been removed.
- Source text and normalized search text occupy separate columns. The block can also record language and text direction, and the document can record its parser version. PDF coordinates and character offsets are tracked in [DR-07](https://github.com/erfansasani/docurisk-ai/issues/7).
