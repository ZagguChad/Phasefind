"""
SQLAlchemy models for the Knowledge module.

Defines the ``KnowledgeEntry`` table that persists Q&A pairs in SQLite.
Vector embeddings for semantic search live in ChromaDB (managed by KnowledgeBase).
"""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def _generate_uuid() -> str:
    """Return a new UUID4 hex string for use as a primary key."""
    return uuid.uuid4().hex


class KnowledgeEntry(Base):
    """A single question-answer knowledge record.

    Attributes:
        id:         Unique identifier (UUID hex).
        question:   The question or prompt.
        answer:     The stored answer.
        category:   Free-form category string.
        source:     Origin of the entry (``"user"``, ``"generated"``,
                    ``"form_learned"``).
        times_used: Counter incremented each time the entry is recalled.
        confidence: Float in ``[0, 1]`` indicating confidence level.
        tags:       JSON-serialised list of string tags.
        created_at: Row creation timestamp.
        updated_at: Row last-update timestamp.
    """

    __tablename__ = "knowledge_entries"

    id: Mapped[str] = mapped_column(
        String(32), primary_key=True, default=_generate_uuid
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(128), nullable=False, index=True, default="general"
    )
    source: Mapped[str] = mapped_column(
        String(64), nullable=False, default="user"
    )
    times_used: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    confidence: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.0
    )
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list

    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<KnowledgeEntry id={self.id!r} "
            f"category={self.category!r} source={self.source!r}>"
        )
