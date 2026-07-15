"""
Safety Module Schemas — POMpil Personal Agent.

Data structures for submission review and the approval workflow.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ApprovalStatus(str, Enum):
    """Approval status of a submission review."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    MODIFIED = "modified"


# ---------------------------------------------------------------------------
# Field-level answer for review
# ---------------------------------------------------------------------------

class FieldAnswer(BaseModel):
    """A single field answer presented for user review."""

    field_id: str = Field(default="", description="DOM element ID.")
    field_label: str
    field_type: str
    proposed_answer: str
    confidence: float = Field(ge=0.0, le=1.0)
    source: str = Field(
        ...,
        description="Where the answer came from (profile, memory, llm, etc.).",
    )
    needs_attention: bool = Field(
        default=False,
        description="True if confidence is low or answer was LLM-generated.",
    )
    reasoning: str = Field(default="", description="Why this answer was chosen.")


# ---------------------------------------------------------------------------
# Submission review
# ---------------------------------------------------------------------------

class SubmissionReview(BaseModel):
    """Comprehensive review of all proposed form answers before submission."""

    review_id: str
    form_url: str
    form_title: str = ""
    answers: list[FieldAnswer] = Field(default_factory=list)
    uploaded_files: list[dict] = Field(
        default_factory=list,
        description="Files queued for upload.",
    )
    missing_required: list[str] = Field(
        default_factory=list,
        description="Labels of required fields that have no answer.",
    )
    low_confidence_fields: list[str] = Field(
        default_factory=list,
        description="Labels of fields with confidence below threshold.",
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Potential issues the user should be aware of.",
    )
    total_fields: int = 0
    filled_fields: int = 0
    approval_status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# API request models
# ---------------------------------------------------------------------------

class ApproveRequest(BaseModel):
    """Approve a submission review."""

    review_id: str


class RejectRequest(BaseModel):
    """Reject a submission review."""

    review_id: str
    reason: str = ""


class ModifyRequest(BaseModel):
    """Modify answers before approval."""

    review_id: str
    changes: dict = Field(
        ...,
        description="Map of field_id → new_answer.",
    )
