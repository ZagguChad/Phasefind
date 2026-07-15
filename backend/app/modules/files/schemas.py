"""
Files Module Schemas — POMpil Personal Agent.

Pydantic schemas for file registration, update, and response.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class FileType(str, Enum):
    """Supported file categories."""

    RESUME = "resume"
    CERTIFICATE = "certificate"
    TRANSCRIPT = "transcript"
    PHOTO = "photo"
    COVER_LETTER = "cover_letter"
    ID_CARD = "id_card"
    OTHER = "other"


# ---------------------------------------------------------------------------
# CRUD schemas
# ---------------------------------------------------------------------------

class FileCreate(BaseModel):
    """Schema for registering a new file."""

    filename: str
    file_type: FileType
    path: str = Field(..., description="Absolute path to the file on disk.")
    tags: list[str] = Field(default_factory=list)
    description: str = ""
    size_bytes: int = 0
    mime_type: str = "application/octet-stream"


class FileUpdate(BaseModel):
    """Schema for updating file metadata."""

    filename: str | None = None
    file_type: FileType | None = None
    tags: list[str] | None = None
    description: str | None = None
    mime_type: str | None = None


class FileResponse(BaseModel):
    """Schema returned to the client."""

    id: int
    filename: str
    file_type: str
    tags: list[str]
    path: str
    description: str
    size_bytes: int
    mime_type: str
    times_used: int
    last_used: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Selection request schemas
# ---------------------------------------------------------------------------

class ResumeSelectRequest(BaseModel):
    """Request to select the best resume for a given context."""

    context: str = Field(
        ...,
        description="Job description, role title, or keywords to match against.",
    )


class FieldSelectRequest(BaseModel):
    """Request to select a file for a specific form field."""

    field_label: str


class ScanDirectoryRequest(BaseModel):
    """Request to scan a directory and auto-register discovered files."""

    directory: str = Field(..., description="Absolute path to the directory to scan.")
