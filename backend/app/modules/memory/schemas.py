"""
Pydantic v2 schemas for the Memory module.

These schemas handle request validation, response serialisation, and
the ``MemoryCategory`` enum used across the module.
"""

from __future__ import annotations

import datetime
import enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ── Category Enum ────────────────────────────────────────────────────────────


class MemoryCategory(str, enum.Enum):
    """Allowed categories for a memory entry."""

    PERSONAL = "personal"
    PROFESSIONAL = "professional"
    EDUCATION = "education"
    EXPERIENCE = "experience"
    DOCUMENTS = "documents"
    SOCIAL = "social"
    PREFERENCES = "preferences"


# ── Request Schemas ──────────────────────────────────────────────────────────


class MemoryCreate(BaseModel):
    """Payload for creating a new memory entry."""

    model_config = ConfigDict(from_attributes=True)

    key: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Short label for the memory (e.g. 'email').",
    )
    value: str = Field(
        ..., min_length=1, description="The content to memorise."
    )
    category: MemoryCategory = Field(
        default=MemoryCategory.PERSONAL,
        description="Category bucket for the memory.",
    )
    metadata: dict[str, Any] | None = Field(
        default=None,
        description="Optional JSON-serialisable metadata.",
    )


class MemoryUpdate(BaseModel):
    """Payload for updating an existing memory entry."""

    model_config = ConfigDict(from_attributes=True)

    key: str | None = Field(default=None, max_length=255)
    value: str | None = Field(default=None)
    category: MemoryCategory | None = Field(default=None)
    metadata: dict[str, Any] | None = Field(default=None)


class MemoryBulkItem(BaseModel):
    """Single item inside a bulk-create/update request."""

    model_config = ConfigDict(from_attributes=True)

    key: str = Field(..., min_length=1, max_length=255)
    value: str = Field(..., min_length=1)
    category: MemoryCategory = Field(default=MemoryCategory.PERSONAL)
    metadata: dict[str, Any] | None = Field(default=None)


class MemoryBulkRequest(BaseModel):
    """Payload for bulk creating / updating memories."""

    items: list[MemoryBulkItem] = Field(
        ..., min_length=1, description="List of memories to upsert."
    )


class MemorySearchRequest(BaseModel):
    """Payload for a semantic memory search."""

    query: str = Field(
        ..., min_length=1, description="Natural language search query."
    )
    category: MemoryCategory | None = Field(
        default=None,
        description="Restrict search to this category.",
    )
    n_results: int = Field(
        default=5, ge=1, le=50, description="Max results to return."
    )


# ── Response Schemas ─────────────────────────────────────────────────────────


class MemoryResponse(BaseModel):
    """Full representation of a stored memory."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    key: str
    value: str
    category: str
    metadata: dict[str, Any] | None = Field(
        default=None, alias="metadata_json"
    )
    created_at: datetime.datetime
    updated_at: datetime.datetime


class MemorySearchResult(BaseModel):
    """A single result from a semantic memory search."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    key: str
    value: str
    category: str
    confidence: float = Field(
        ge=0.0, le=1.0, description="Semantic similarity score."
    )
    metadata: dict[str, Any] | None = None
