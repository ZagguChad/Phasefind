"""
Decision Module Schemas — POMpil Personal Agent.

Defines the data structures for answer resolution, field resolution,
and strategy classification.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from app.modules.browser.schemas import FormField


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ResolutionStrategy(str, Enum):
    """Strategy used to resolve a form field answer."""

    EXACT_MATCH = "exact_match"
    SEMANTIC_MATCH = "semantic_match"
    PROFILE_LOOKUP = "profile_lookup"
    KNOWLEDGE_BASE = "knowledge_base"
    LLM_GENERATION = "llm_generation"
    USER_INPUT = "user_input"


# ---------------------------------------------------------------------------
# Core result models
# ---------------------------------------------------------------------------

class AnswerResult(BaseModel):
    """The resolved answer for a single form field."""

    answer: str = Field(
        ...,
        description="The answer to fill into the field.",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Confidence score from 0.0 (no confidence) to 1.0 (certain).",
    )
    source: str = Field(
        ...,
        description=(
            "Origin of the answer: memory_exact, memory_semantic, profile, "
            "knowledge_base, llm_generated, user_input."
        ),
    )
    strategy: ResolutionStrategy = Field(
        ...,
        description="The resolution strategy that produced this answer.",
    )
    reasoning: str = Field(
        ...,
        description="Human-readable explanation of why this answer was chosen.",
    )
    needs_review: bool = Field(
        default=False,
        description="Whether the user should double-check this answer.",
    )
    alternatives: list[str] = Field(
        default_factory=list,
        description="Other possible answers considered.",
    )


class FieldResolution(BaseModel):
    """Pairs a form field with its resolved answer."""

    field: FormField
    result: AnswerResult


# ---------------------------------------------------------------------------
# Batch resolution request / response
# ---------------------------------------------------------------------------

class BatchResolveRequest(BaseModel):
    """Request to resolve multiple fields at once."""

    fields: list[FormField]
    context: dict | None = Field(
        default=None,
        description="Additional context (e.g., page URL, form title).",
    )


class BatchResolveResponse(BaseModel):
    """Response containing resolutions for all requested fields."""

    resolutions: list[FieldResolution]
    unresolved: list[FormField] = Field(
        default_factory=list,
        description="Fields that could not be resolved automatically.",
    )
    average_confidence: float = Field(
        default=0.0,
        description="Average confidence across all resolved fields.",
    )
