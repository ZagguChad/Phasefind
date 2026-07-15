"""
Pydantic v2 schemas for the Knowledge module.

Covers creation, update, search, and response serialisation for
Q&A knowledge entries.
"""

from __future__ import annotations

import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ── Request Schemas ──────────────────────────────────────────────────────────


class KnowledgeCreate(BaseModel):
    """Payload for creating a new knowledge entry."""

    model_config = ConfigDict(from_attributes=True)

    question: str = Field(..., min_length=1, description="The question text.")
    answer: str = Field(..., min_length=1, description="The answer text.")
    category: str = Field(
        default="general", max_length=128, description="Category label."
    )
    source: str = Field(
        default="user",
        max_length=64,
        description="Origin of entry ('user', 'generated', 'form_learned').",
    )
    tags: list[str] | None = Field(
        default=None, description="List of string tags."
    )


class KnowledgeUpdate(BaseModel):
    """Partial update for a knowledge entry."""

    model_config = ConfigDict(from_attributes=True)

    question: str | None = None
    answer: str | None = None
    category: str | None = None
    source: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    tags: list[str] | None = None


class KnowledgeSearchRequest(BaseModel):
    """Payload for a semantic knowledge search."""

    query: str = Field(
        ..., min_length=1, description="Natural language search query."
    )
    n_results: int = Field(
        default=5, ge=1, le=50, description="Max results to return."
    )
    category: str | None = Field(
        default=None, description="Optional category filter."
    )


class KnowledgeLearnRequest(BaseModel):
    """Payload for the ``/learn`` endpoint — learns from a form submission."""

    question: str = Field(
        ..., min_length=1, description="Question / form label."
    )
    answer: str = Field(
        ..., min_length=1, description="Answer provided by the user."
    )
    category: str = Field(default="form", max_length=128)
    tags: list[str] | None = None


# ── Response Schemas ─────────────────────────────────────────────────────────


class KnowledgeResponse(BaseModel):
    """Full representation of a knowledge entry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    question: str
    answer: str
    category: str
    source: str
    times_used: int
    confidence: float
    tags: list[str] | None = None
    created_at: datetime.datetime
    updated_at: datetime.datetime


class KnowledgeSearchResult(BaseModel):
    """A single result from a semantic knowledge search."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    question: str
    answer: str
    category: str
    confidence: float = Field(
        ge=0.0, le=1.0, description="Semantic similarity score."
    )
    source: str
    times_used: int
    tags: list[str] | None = None
