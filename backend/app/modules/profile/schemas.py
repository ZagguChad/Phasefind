"""
Pydantic v2 schemas for the Profile module.

All JSON-backed list/dict fields use native Python types; the manager
handles serialisation to/from the SQLAlchemy TEXT columns.
"""

from __future__ import annotations

import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ── Request Schemas ──────────────────────────────────────────────────────────


class ProfileCreate(BaseModel):
    """Payload used during the initial setup wizard."""

    model_config = ConfigDict(from_attributes=True)

    # Personal
    name: str | None = Field(default=None, max_length=255)
    age: int | None = Field(default=None, ge=0, le=200)
    gender: str | None = Field(default=None, max_length=32)
    date_of_birth: str | None = Field(default=None, max_length=32)

    # Address
    address: str | None = None
    city: str | None = Field(default=None, max_length=128)
    state: str | None = Field(default=None, max_length=128)
    country: str | None = Field(default=None, max_length=128)
    zip_code: str | None = Field(default=None, max_length=20)

    # Contact & Links
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    linkedin: str | None = Field(default=None, max_length=512)
    github: str | None = Field(default=None, max_length=512)
    portfolio_url: str | None = Field(default=None, max_length=512)

    # Education
    college_name: str | None = Field(default=None, max_length=255)
    degree: str | None = Field(default=None, max_length=128)
    branch: str | None = Field(default=None, max_length=128)
    cgpa: str | None = Field(default=None, max_length=16)
    graduation_year: int | None = Field(default=None, ge=1900, le=2100)
    enrollment_number: str | None = Field(default=None, max_length=64)

    # Skills & Technical
    skills: list[str] | None = None
    coding_languages: list[str] | None = None

    # Experience & Achievements
    projects: list[dict[str, Any]] | None = None
    achievements: list[str] | None = None
    certificates: list[dict[str, Any]] | None = None
    internships: list[dict[str, Any]] | None = None

    # Social & Preferences
    social_profiles: dict[str, str] | None = None
    custom_notes: str | None = None
    preferred_responses: dict[str, Any] | None = None


class ProfileUpdate(BaseModel):
    """Partial update for the user profile.  Only supplied fields are changed."""

    model_config = ConfigDict(from_attributes=True)

    # All fields are optional — only sent fields are applied.
    name: str | None = None
    age: int | None = None
    gender: str | None = None
    date_of_birth: str | None = None

    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    zip_code: str | None = None

    phone: str | None = None
    email: str | None = None
    linkedin: str | None = None
    github: str | None = None
    portfolio_url: str | None = None

    college_name: str | None = None
    degree: str | None = None
    branch: str | None = None
    cgpa: str | None = None
    graduation_year: int | None = None
    enrollment_number: str | None = None

    skills: list[str] | None = None
    coding_languages: list[str] | None = None

    projects: list[dict[str, Any]] | None = None
    achievements: list[str] | None = None
    certificates: list[dict[str, Any]] | None = None
    internships: list[dict[str, Any]] | None = None

    social_profiles: dict[str, str] | None = None
    custom_notes: str | None = None
    preferred_responses: dict[str, Any] | None = None


class ProfileField(BaseModel):
    """Payload for updating a single profile field."""

    field_name: str = Field(
        ..., min_length=1, description="Name of the profile column to update."
    )
    value: Any = Field(..., description="New value for the field.")


class ProfileImportRequest(BaseModel):
    """Wrapper for importing a full profile from a JSON dict."""

    data: dict[str, Any] = Field(
        ..., description="Complete or partial profile dictionary."
    )


# ── Response Schemas ─────────────────────────────────────────────────────────


class ProfileResponse(BaseModel):
    """Full representation of the user profile."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str | None = None
    age: int | None = None
    gender: str | None = None
    date_of_birth: str | None = None

    address: str | None = None
    city: str | None = None
    state: str | None = None
    country: str | None = None
    zip_code: str | None = None

    phone: str | None = None
    email: str | None = None
    linkedin: str | None = None
    github: str | None = None
    portfolio_url: str | None = None

    college_name: str | None = None
    degree: str | None = None
    branch: str | None = None
    cgpa: str | None = None
    graduation_year: int | None = None
    enrollment_number: str | None = None

    skills: list[str] | None = None
    coding_languages: list[str] | None = None

    projects: list[dict[str, Any]] | None = None
    achievements: list[str] | None = None
    certificates: list[dict[str, Any]] | None = None
    internships: list[dict[str, Any]] | None = None

    social_profiles: dict[str, str] | None = None
    custom_notes: str | None = None
    preferred_responses: dict[str, Any] | None = None

    created_at: datetime.datetime
    updated_at: datetime.datetime
