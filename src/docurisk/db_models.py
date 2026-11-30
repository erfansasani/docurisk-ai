"""SQLAlchemy models for the versioned PostgreSQL document schema."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text as sql_text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_text("CURRENT_TIMESTAMP")
    )


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="ck_documents_sha256"),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_documents_status",
        ),
        UniqueConstraint("storage_key", name="uq_documents_storage_key"),
        Index("ix_documents_workspace_status", "workspace_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(
        ForeignKey("workspaces.id", name="fk_documents_workspace", ondelete="RESTRICT")
    )
    storage_key: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), server_default=sql_text("'queued'"))
    parser_version: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql_text("CURRENT_TIMESTAMP")
    )


class Page(Base):
    __tablename__ = "pages"
    __table_args__ = (
        CheckConstraint("page_number >= 1", name="ck_pages_page_number"),
    )

    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("documents.id", name="fk_pages_document", ondelete="CASCADE"),
        primary_key=True,
    )
    page_number: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    markdown: Mapped[str] = mapped_column(Text)


class Block(Base):
    __tablename__ = "blocks"
    __table_args__ = (
        ForeignKeyConstraint(
            ("document_id", "page_number"),
            ("pages.document_id", "pages.page_number"),
            name="fk_blocks_page",
            ondelete="CASCADE",
        ),
        CheckConstraint("block_number >= 1", name="ck_blocks_block_number"),
        CheckConstraint("text_direction IN ('ltr', 'rtl')", name="ck_blocks_text_direction"),
    )

    document_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    page_number: Mapped[int] = mapped_column(primary_key=True)
    block_number: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(Text)
    source_text: Mapped[str] = mapped_column(Text)
    normalized_text: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    text_direction: Mapped[str | None] = mapped_column(String(3))
