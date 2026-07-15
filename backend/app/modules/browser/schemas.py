"""
Pydantic schemas and data models for the Browser module.

Defines structured representations of form fields, detection results,
browser status, and filling actions used throughout the form automation pipeline.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ElementType(str, Enum):
    """Normalized HTML element / input types recognised by POMpil."""

    TEXT = "text"
    EMAIL = "email"
    TEL = "tel"
    URL = "url"
    NUMBER = "number"
    DATE = "date"
    DATETIME_LOCAL = "datetime-local"
    TIME = "time"
    MONTH = "month"
    WEEK = "week"
    SELECT = "select"
    RADIO = "radio"
    CHECKBOX = "checkbox"
    FILE = "file"
    TEXTAREA = "textarea"
    HIDDEN = "hidden"
    PASSWORD = "password"
    COLOR = "color"
    RANGE = "range"
    SEARCH = "search"
    CONTENTEDITABLE = "contenteditable"
    UNKNOWN = "unknown"


class ActionType(str, Enum):
    """The kind of interaction to perform on a form field."""

    FILL = "fill"
    SELECT = "select"
    CHECK = "check"
    UNCHECK = "uncheck"
    UPLOAD = "upload"
    CLICK = "click"
    CLEAR = "clear"


# ---------------------------------------------------------------------------
# Form field
# ---------------------------------------------------------------------------


class FormField(BaseModel):
    """Represents a single interactive form element detected on the page."""

    element_type: ElementType = Field(
        default=ElementType.TEXT,
        description="Normalised type of the HTML element.",
    )
    label: str = Field(
        default="",
        description="Human-readable label text associated with this field.",
    )
    name: str = Field(default="", description="HTML `name` attribute.")
    id: str = Field(default="", description="HTML `id` attribute.")
    placeholder: str = Field(default="", description="Placeholder text.")
    options: list[str] = Field(
        default_factory=list,
        description="Available option labels for select / radio / checkbox groups.",
    )
    required: bool = Field(
        default=False,
        description="Whether the field is marked as required.",
    )
    current_value: str = Field(
        default="",
        description="Pre-filled / default value if any.",
    )
    selector: str = Field(
        default="",
        description="Best CSS / ARIA selector to interact with this field.",
    )
    context_clues: list[str] = Field(
        default_factory=list,
        description="Surrounding text, aria attributes, and nearby labels for disambiguation.",
    )
    field_group: str = Field(
        default="",
        description="Group name (fieldset legend or section heading).",
    )
    validation_pattern: str = Field(
        default="",
        description="HTML `pattern` attribute if present.",
    )
    max_length: int | None = Field(
        default=None,
        description="HTML `maxlength` attribute.",
    )
    autocomplete: str = Field(
        default="",
        description="HTML `autocomplete` attribute hint.",
    )


# ---------------------------------------------------------------------------
# Detection result
# ---------------------------------------------------------------------------


class FormMetadata(BaseModel):
    """Metadata about the detected form container."""

    title: str = Field(default="", description="Form title or heading.")
    action_url: str = Field(default="", description="Form `action` URL.")
    method: str = Field(default="", description="Form HTTP method (GET/POST).")
    form_id: str = Field(default="", description="Form `id` attribute.")
    form_name: str = Field(default="", description="Form `name` attribute.")
    form_provider: str = Field(
        default="standard",
        description="Detected provider: standard, google_forms, typeform, microsoft_forms, spa.",
    )


class FormDetectionResult(BaseModel):
    """Result of scanning a page for interactive form elements."""

    fields: list[FormField] = Field(default_factory=list)
    metadata: FormMetadata = Field(default_factory=FormMetadata)
    page_url: str = Field(default="")
    page_title: str = Field(default="")
    total_fields: int = Field(default=0)
    detection_errors: list[str] = Field(
        default_factory=list,
        description="Non-fatal issues encountered during detection.",
    )


# ---------------------------------------------------------------------------
# Filling actions & results
# ---------------------------------------------------------------------------


class FormFillingAction(BaseModel):
    """A single instruction to fill / interact with a form field."""

    field: FormField
    value: str = Field(default="", description="The value to fill / select.")
    action_type: ActionType = Field(default=ActionType.FILL)


class FieldFillResult(BaseModel):
    """Outcome of attempting to fill one field."""

    field_label: str = ""
    field_selector: str = ""
    success: bool = True
    error: str = ""
    actual_value: str = ""


# ---------------------------------------------------------------------------
# Browser / page status
# ---------------------------------------------------------------------------


class BrowserStatus(BaseModel):
    """Snapshot of the current browser state."""

    url: str = ""
    title: str = ""
    is_loading: bool = False
    is_alive: bool = False
    screenshot_base64: str = ""


class PageInfo(BaseModel):
    """Lightweight page summary returned after navigation."""

    url: str = ""
    title: str = ""
    forms_detected: int = 0
    screenshot: str = Field(default="", description="Base64-encoded PNG screenshot.")


# ---------------------------------------------------------------------------
# Request / response helpers used by the router
# ---------------------------------------------------------------------------


class NavigateRequest(BaseModel):
    url: str


class ClickRequest(BaseModel):
    text: str


class FillAllRequest(BaseModel):
    actions: list[FormFillingAction]


class FillAllResponse(BaseModel):
    results: list[FieldFillResult]
    all_succeeded: bool = True
