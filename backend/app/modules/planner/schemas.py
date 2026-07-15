"""
Planner Module Schemas — POMpil Personal Agent.

Data structures for form-filling plans, execution steps, and sessions.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field

from app.modules.browser.schemas import FormField
from app.modules.decision.schemas import FieldResolution


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class PlanStatus(str, Enum):
    """Lifecycle status of a form-filling plan."""

    DRAFT = "draft"
    USER_REVIEW = "user_review"
    APPROVED = "approved"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class StepAction(str, Enum):
    """Action type for a plan step."""

    FILL = "fill"
    SELECT = "select"
    CHECK = "check"
    UPLOAD = "upload"
    CLICK = "click"
    NAVIGATE = "navigate"
    WAIT = "wait"


class StepStatus(str, Enum):
    """Status of an individual plan step."""

    PENDING = "pending"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


# ---------------------------------------------------------------------------
# Plan step
# ---------------------------------------------------------------------------

class PlanStep(BaseModel):
    """A single atomic action within a form-filling plan."""

    step_number: int
    action: StepAction
    field_id: str = Field(default="", description="ID of the target DOM element.")
    field_label: str = Field(default="", description="Human-readable field label.")
    value: str = Field(default="", description="Value to fill / option to select.")
    status: StepStatus = StepStatus.PENDING
    error: str | None = None
    retries: int = Field(default=0, description="Number of retry attempts so far.")


# ---------------------------------------------------------------------------
# Form-filling plan
# ---------------------------------------------------------------------------

class FormFillingPlan(BaseModel):
    """Complete plan for filling a web form."""

    plan_id: str
    form_url: str
    form_title: str = ""
    total_fields: int = 0
    resolutions: list[FieldResolution] = Field(default_factory=list)
    unresolved_fields: list[FormField] = Field(
        default_factory=list,
        description="Fields that require user input.",
    )
    upload_files: list[dict] = Field(
        default_factory=list,
        description="Files to upload, each with field_id, file_path, file_type.",
    )
    estimated_confidence: float = Field(
        default=0.0,
        description="Average confidence across all resolutions.",
    )
    status: PlanStatus = PlanStatus.DRAFT
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ---------------------------------------------------------------------------
# Form session (execution state)
# ---------------------------------------------------------------------------

class FormSession(BaseModel):
    """Tracks the execution state of a form-filling session."""

    session_id: str
    plan: FormFillingPlan
    steps: list[PlanStep] = Field(default_factory=list)
    current_step: int = 0
    status: str = "pending"
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None
    logs: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# API request / response models
# ---------------------------------------------------------------------------

class PlanRequest(BaseModel):
    """Request to create a form-filling plan."""

    url: str = Field(..., description="URL of the form to fill.")


class ExecuteRequest(BaseModel):
    """Request to execute an approved plan."""

    plan_id: str
    overrides: dict = Field(
        default_factory=dict,
        description="User overrides: {field_id: new_value}.",
    )


class UserInputRequest(BaseModel):
    """Request to provide user input for an unresolved field."""

    session_id: str
    field_id: str
    answer: str


class CancelRequest(BaseModel):
    """Request to cancel a session."""

    session_id: str


class SessionResponse(BaseModel):
    """Public session status response."""

    session_id: str
    status: str
    current_step: int
    total_steps: int
    completed_at: datetime | None = None
    logs: list[str] = Field(default_factory=list)
