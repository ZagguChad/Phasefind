"""
SQLAlchemy models for the Profile module.

Defines the ``UserProfile`` table that stores all personal, professional,
educational, and preference data for the single local user.
"""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def _generate_uuid() -> str:
    """Return a new UUID4 hex string for use as a primary key."""
    return uuid.uuid4().hex


class UserProfile(Base):
    """Single-row table holding the complete user profile.

    JSON-typed fields (``skills``, ``projects``, etc.) are serialised as TEXT
    and parsed in the Pydantic layer.  This keeps the model portable across
    SQLite and other backends.
    """

    __tablename__ = "user_profiles"

    # ── Primary Key ──────────────────────────────────────────────────────
    id: Mapped[str] = mapped_column(
        String(32), primary_key=True, default=_generate_uuid
    )

    # ── Personal Information ─────────────────────────────────────────────
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(32), nullable=True)
    date_of_birth: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # ── Address ──────────────────────────────────────────────────────────
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(128), nullable=True)
    state: Mapped[str | None] = mapped_column(String(128), nullable=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    zip_code: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # ── Contact & Links ──────────────────────────────────────────────────
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    linkedin: Mapped[str | None] = mapped_column(String(512), nullable=True)
    github: Mapped[str | None] = mapped_column(String(512), nullable=True)
    portfolio_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # ── Education ────────────────────────────────────────────────────────
    college_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    degree: Mapped[str | None] = mapped_column(String(128), nullable=True)
    branch: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cgpa: Mapped[str | None] = mapped_column(String(16), nullable=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enrollment_number: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    # ── Skills & Technical ───────────────────────────────────────────────
    skills: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list
    coding_languages: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # JSON list

    # ── Experience & Achievements ────────────────────────────────────────
    projects: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list
    achievements: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # JSON list
    certificates: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # JSON list
    internships: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # JSON list

    # ── Social & Preferences ────────────────────────────────────────────
    social_profiles: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # JSON dict
    custom_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_responses: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )  # JSON dict

    # ── Timestamps ───────────────────────────────────────────────────────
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

    # ── Columns that hold JSON data (used by the manager for ser/de) ────
    JSON_FIELDS: frozenset[str] = frozenset(
        {
            "skills",
            "coding_languages",
            "projects",
            "achievements",
            "certificates",
            "internships",
            "social_profiles",
            "preferred_responses",
        }
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<UserProfile id={self.id!r} name={self.name!r}>"
