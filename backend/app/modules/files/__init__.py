"""
Files Module — POMpil Personal Agent.

Manages user files (resumes, certificates, transcripts, photos, etc.)
with smart selection logic for form uploads.
"""

from app.modules.files.manager import FileManager
from app.modules.files.models import FileRecord
from app.modules.files.schemas import (
    FileCreate,
    FileResponse,
    FileType,
    FileUpdate,
)

__all__ = [
    "FileManager",
    "FileRecord",
    "FileCreate",
    "FileUpdate",
    "FileResponse",
    "FileType",
]
