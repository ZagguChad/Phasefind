"""
Files Module — SQLAlchemy model for registered files.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class FileRecord(Base):
    """Persistent record of a user-registered file (resume, certificate, etc.)."""

    __tablename__ = "file_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    filename: Mapped[str] = mapped_column(
        String(512), nullable=False, comment="Original filename.",
    )
    file_type: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment=(
            "Logical type: resume, certificate, transcript, photo, "
            "cover_letter, id_card, other."
        ),
    )
    tags: Mapped[list] = mapped_column(
        JSON,
        default=list,
        nullable=False,
        comment="Arbitrary tags for categorisation, e.g. ['ml', 'internship'].",
    )
    path: Mapped[str] = mapped_column(
        Text, nullable=False, unique=True, comment="Absolute path on disk.",
    )
    description: Mapped[str] = mapped_column(
        Text, default="", nullable=False, comment="User-provided description.",
    )
    size_bytes: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="File size in bytes.",
    )
    mime_type: Mapped[str] = mapped_column(
        String(128), default="application/octet-stream", nullable=False,
    )
    times_used: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False, comment="Number of times uploaded.",
    )
    last_used: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True, comment="Last time this file was uploaded.",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"<FileRecord id={self.id} filename={self.filename!r} "
            f"type={self.file_type!r}>"
        )
