"""
SQLAlchemy models for the Memory module.

Defines the ``MemoryEntry`` table that persists every memory in SQLite.
The companion vector representation lives in ChromaDB (managed by MemoryEngine).
"""

from __future__ import annotations

import datetime
import uuid
from typing import Any

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def _generate_uuid() -> str:
    """Return a new UUID4 hex string for use as a primary key."""
    return uuid.uuid4().hex


class MemoryEntry(Base):
    """A single memory record stored by the agent on behalf of the user.

    Attributes:
        id:            Unique identifier (UUID hex).
        key:           Short human-readable label (e.g. ``"email"``).
        value:         The actual memorized content.
        category:      One of the predefined ``MemoryCategory`` values.
        metadata_json: Arbitrary JSON metadata (stored as TEXT).
        created_at:    Row creation timestamp (server-default).
        updated_at:    Row last-update timestamp (auto-updated).
    """

    __tablename__ = "memory_entries"

    id: Mapped[str] = mapped_column(
        String(32),
        primary_key=True,
        default=_generate_uuid,
    )
    key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        default="personal",
    )
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)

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
            f"<MemoryEntry id={self.id!r} key={self.key!r} "
            f"category={self.category!r}>"
        )
