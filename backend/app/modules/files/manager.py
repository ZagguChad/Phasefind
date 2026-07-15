"""
FileManager — core logic for the Files module.
===============================================

Handles registration, metadata updates, directory scanning, and smart resume/file
selection based on form context.
"""

from __future__ import annotations

import logging
import mimetypes
import os
from datetime import datetime
from pathlib import Path
from typing import Any, List, Optional

from sqlalchemy import select, update as sa_update, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.files.models import FileRecord
from app.modules.files.schemas import FileCreate, FileUpdate, FileType

logger = logging.getLogger(__name__)


class FileManager:
    """Manages file metadata registry in SQLite and supports smart file resolution."""

    async def register_file(
        self,
        db: AsyncSession,
        *,
        path: str,
        file_type: str,
        tags: List[str] | None = None,
        description: str = "",
    ) -> FileRecord:
        """Register a file in the database. Auto-detects size and mime type."""
        file_path = Path(path)
        if not file_path.is_file():
            raise FileNotFoundError(f"File not found at path: {path}")

        # Resolve absolute path
        abs_path = str(file_path.resolve())

        # Check if already registered
        stmt = select(FileRecord).where(FileRecord.path == abs_path)
        result = await db.execute(stmt)
        existing = result.scalar_one_or_none()
        if existing:
            logger.info("File already registered: %s. Updating record.", abs_path)
            existing.file_type = file_type
            existing.tags = tags or []
            existing.description = description
            existing.size_bytes = file_path.stat().st_size
            mime, _ = mimetypes.guess_type(abs_path)
            existing.mime_type = mime or "application/octet-stream"
            await db.commit()
            await db.refresh(existing)
            return existing

        # Get file stats
        size_bytes = file_path.stat().st_size
        mime, _ = mimetypes.guess_type(abs_path)
        mime_type = mime or "application/octet-stream"
        filename = file_path.name

        record = FileRecord(
            filename=filename,
            file_type=file_type,
            path=abs_path,
            tags=tags or [],
            description=description,
            size_bytes=size_bytes,
            mime_type=mime_type,
        )

        db.add(record)
        await db.commit()
        await db.refresh(record)
        logger.info("Registered file %d (%s) as %s", record.id, filename, file_type)
        return record

    async def get_files(
        self,
        db: AsyncSession,
        *,
        file_type: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> List[FileRecord]:
        """List files in the registry, optionally filtered by type and tags."""
        stmt = select(FileRecord).order_by(FileRecord.created_at.desc())
        if file_type:
            stmt = stmt.where(FileRecord.file_type == file_type)
        
        result = await db.execute(stmt)
        records = result.scalars().all()

        if tags:
            # Filter rows where at least one of the tags matches
            filtered = []
            for r in records:
                # r.tags is JSON (list)
                if any(tag.lower() in [t.lower() for t in r.tags] for tag in tags):
                    filtered.append(r)
            return filtered
        
        return list(records)

    async def get_all(self, db: AsyncSession) -> List[FileRecord]:
        """Get all registered files."""
        stmt = select(FileRecord).order_by(FileRecord.created_at.desc())
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, db: AsyncSession, file_id: int) -> Optional[FileRecord]:
        """Fetch a single record by ID."""
        stmt = select(FileRecord).where(FileRecord.id == file_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def update_file(
        self,
        db: AsyncSession,
        *,
        file_id: int,
        data: FileUpdate,
    ) -> Optional[FileRecord]:
        """Update file metadata."""
        stmt = select(FileRecord).where(FileRecord.id == file_id)
        result = await db.execute(stmt)
        record = result.scalar_one_or_none()
        if not record:
            return None

        update_fields = data.model_dump(exclude_unset=True)
        for field, val in update_fields.items():
            if hasattr(record, field):
                setattr(record, field, val)

        await db.commit()
        await db.refresh(record)
        logger.info("Updated file record %d", file_id)
        return record

    async def delete_file(self, db: AsyncSession, file_id: int) -> bool:
        """Remove file from database registry (does NOT delete physical file)."""
        stmt = select(FileRecord).where(FileRecord.id == file_id)
        result = await db.execute(stmt)
        record = result.scalar_one_or_none()
        if not record:
            return False

        await db.delete(record)
        await db.commit()
        logger.info("Deleted file record %d", file_id)
        return True

    async def select_best_resume(self, db: AsyncSession, context: str) -> Optional[FileRecord]:
        """Smart selection of user resume based on job description / context keywords."""
        stmt = select(FileRecord).where(FileRecord.file_type == FileType.RESUME.value)
        result = await db.execute(stmt)
        resumes = list(result.scalars().all())

        if not resumes:
            logger.warning("No resumes registered in the system.")
            return None

        context_lower = context.lower()

        # Keyword mapping to tags
        category_keywords = {
            "ml": ["ml", "machine learning", "data science", "ai", "artificial intelligence", "nlp", "vision", "deep learning"],
            "internship": ["intern", "internship", "coop", "student"],
            "research": ["research", "paper", "publication", "lab", "thesis", "academic"],
            "software": ["software", "sde", "engineer", "backend", "frontend", "developer", "fullstack", "programming"]
        }

        # Determine target categories based on match frequency
        scores = {"ml": 0, "internship": 0, "research": 0, "software": 0}
        for category, kw_list in category_keywords.items():
            for kw in kw_list:
                if kw in context_lower:
                    scores[category] += 1

        target_category = max(scores, key=lambda k: scores[k])
        # If no keywords matched, default to software/general
        if scores[target_category] == 0:
            target_category = "software"

        logger.info("Smart resume selection determined target category: %s", target_category)

        # 1. Look for resumes matching the target category in their tags
        for resume in resumes:
            # resume.tags is a list
            resume_tags_lower = [t.lower() for t in resume.tags]
            if target_category in resume_tags_lower:
                logger.info("Selected resume based on tag match: %s", resume.filename)
                return resume

        # 2. Look for target category in filename as fallback
        for resume in resumes:
            if target_category in resume.filename.lower():
                logger.info("Selected resume based on filename match: %s", resume.filename)
                return resume

        # 3. Default to the most recently updated resume
        resumes.sort(key=lambda r: r.updated_at, reverse=True)
        logger.info("No matching category resume found. Defaulting to latest resume: %s", resumes[0].filename)
        return resumes[0]

    async def select_file_for_upload(self, db: AsyncSession, field_label: str) -> Optional[FileRecord]:
        """Matches a form field label to the most appropriate registered file type."""
        lbl_lower = field_label.lower()

        # Determine the logical file type
        target_type: Optional[str] = None
        if any(w in lbl_lower for w in ["resume", "cv", "vitae"]):
            target_type = FileType.RESUME.value
        elif any(w in lbl_lower for w in ["transcript", "grade", "marksheet"]):
            target_type = FileType.TRANSCRIPT.value
        elif any(w in lbl_lower for w in ["photo", "picture", "headshot", "avatar", "image"]):
            target_type = FileType.PHOTO.value
        elif any(w in lbl_lower for w in ["cover letter", "letter of intent", "motivation"]):
            target_type = FileType.COVER_LETTER.value
        elif any(w in lbl_lower for w in ["certificate", "cert", "award"]):
            target_type = FileType.CERTIFICATE.value
        elif any(w in lbl_lower for w in ["id", "passport", "card", "aadhar", "pan", "license"]):
            target_type = FileType.ID_CARD.value
        else:
            target_type = FileType.OTHER.value

        logger.info("Field label '%s' mapped to target file type: %s", field_label, target_type)

        if target_type == FileType.RESUME.value:
            return await self.select_best_resume(db, context=field_label)

        # For other types, fetch matching files and choose the most recently used / created
        stmt = select(FileRecord).where(FileRecord.file_type == target_type).order_by(FileRecord.created_at.desc())
        result = await db.execute(stmt)
        candidates = list(result.scalars().all())
        if candidates:
            return candidates[0]

        # If none of the specific type, fall back to "other" files
        if target_type != FileType.OTHER.value:
            stmt = select(FileRecord).where(FileRecord.file_type == FileType.OTHER.value).order_by(FileRecord.created_at.desc())
            result = await db.execute(stmt)
            others = list(result.scalars().all())
            if others:
                return others[0]

        return None

    async def scan_directory(self, db: AsyncSession, directory_path: str) -> List[FileRecord]:
        """Scans a directory for common documents and registers them automatically."""
        dir_path = Path(directory_path)
        if not dir_path.is_dir():
            raise NotADirectoryError(f"Directory not found: {directory_path}")

        registered = []
        # Look for PDF, DOCX, PNG, JPG
        extensions = [".pdf", ".docx", ".png", ".jpg", ".jpeg"]
        
        for file in dir_path.iterdir():
            if file.is_file() and file.suffix.lower() in extensions:
                fname_lower = file.name.lower()
                
                # Guess logical file type
                file_type = FileType.OTHER.value
                tags = []
                
                if "resume" in fname_lower or "cv" in fname_lower:
                    file_type = FileType.RESUME.value
                    if "ml" in fname_lower or "machine" in fname_lower:
                        tags.append("ml")
                    if "intern" in fname_lower:
                        tags.append("internship")
                    if "research" in fname_lower:
                        tags.append("research")
                    if "software" in fname_lower or "sde" in fname_lower:
                        tags.append("software")
                elif "transcript" in fname_lower or "grade" in fname_lower or "marks" in fname_lower:
                    file_type = FileType.TRANSCRIPT.value
                elif "photo" in fname_lower or "passport" in fname_lower or "picture" in fname_lower:
                    file_type = FileType.PHOTO.value
                elif "cover" in fname_lower or "letter" in fname_lower:
                    file_type = FileType.COVER_LETTER.value
                elif "certificate" in fname_lower or "cert" in fname_lower:
                    file_type = FileType.CERTIFICATE.value
                elif "id" in fname_lower or "passport" in fname_lower or "aadhar" in fname_lower:
                    file_type = FileType.ID_CARD.value

                try:
                    record = await self.register_file(
                        db,
                        path=str(file.resolve()),
                        file_type=file_type,
                        tags=tags,
                        description=f"Auto-registered during directory scan of {directory_path}",
                    )
                    registered.append(record)
                except Exception as exc:
                    logger.error("Failed to auto-register file %s: %s", file.name, exc)
                    
        return registered
