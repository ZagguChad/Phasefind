"""
Files API Router
================

Exposes endpoints for file uploading, registration, metadata updates, directory scanning,
and smart file/resume selection.
"""

from __future__ import annotations

import logging
import os
import shutil
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.database import get_db
from app.modules.files.manager import FileManager
from app.modules.files.schemas import (
    FileCreate,
    FileResponse,
    FileUpdate,
    ResumeSelectRequest,
    FieldSelectRequest,
    ScanDirectoryRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter()
manager = FileManager()


@router.post("/upload", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(...),
    file_type: str = Form(...),
    tags: Optional[str] = Form(None),  # Comma-separated list of tags
    description: str = Form(""),
    db: AsyncSession = Depends(get_db)
):
    """Upload a file to the server's local directory and register it in the DB."""
    settings = get_settings()
    
    # Check directory exists
    settings.ensure_directories()
    
    # Parse tags
    parsed_tags = []
    if tags:
        parsed_tags = [t.strip() for t in tags.split(",") if t.strip()]

    # Save to disk
    target_path = settings.files_path / file.filename
    try:
        with open(target_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as exc:
        logger.error("Failed to write uploaded file to disk: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to write file to disk: {exc}"
        )

    # Register in DB
    try:
        record = await manager.register_file(
            db=db,
            path=str(target_path.resolve()),
            file_type=file_type,
            tags=parsed_tags,
            description=description
        )
        return record
    except Exception as exc:
        logger.error("Failed to register uploaded file in DB: %s", exc)
        # Attempt disk cleanup
        if os.path.exists(target_path):
            os.remove(target_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to register file in database: {exc}"
        )


@router.post("/register", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def register_existing_file(
    data: FileCreate,
    db: AsyncSession = Depends(get_db)
):
    """Register an existing file on the local filesystem in the database registry."""
    try:
        return await manager.register_file(
            db=db,
            path=data.path,
            file_type=data.file_type.value,
            tags=data.tags,
            description=data.description
        )
    except FileNotFoundError as fnf:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(fnf)
        )
    except Exception as exc:
        logger.error("Failed to register file: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to register file: {exc}"
        )


@router.get("/", response_model=List[FileResponse])
async def list_files(
    file_type: Optional[str] = None,
    tags: Optional[str] = None,  # Comma-separated
    db: AsyncSession = Depends(get_db)
):
    """List all registered files, optionally filtered by type and tags."""
    try:
        tag_list = None
        if tags:
            tag_list = [t.strip() for t in tags.split(",") if t.strip()]
        return await manager.get_files(db=db, file_type=file_type, tags=tag_list)
    except Exception as exc:
        logger.error("Failed to list files: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch files: {exc}"
        )


@router.get("/{file_id}", response_model=FileResponse)
async def get_file_record(
    file_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Retrieve a single file record by ID."""
    record = await manager.get_by_id(db=db, file_id=file_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File record with ID {file_id} not found."
        )
    return record


@router.put("/{file_id}", response_model=FileResponse)
async def update_file_record(
    file_id: int,
    data: FileUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update metadata of a registered file."""
    record = await manager.update_file(db=db, file_id=file_id, data=data)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File record with ID {file_id} not found."
        )
    return record


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file_record(
    file_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Delete a file from the database registry (does NOT delete physical file)."""
    deleted = await manager.delete_file(db=db, file_id=file_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File record with ID {file_id} not found."
        )


@router.post("/select-resume", response_model=Optional[FileResponse])
async def select_best_resume(
    request: ResumeSelectRequest,
    db: AsyncSession = Depends(get_db)
):
    """Perform smart selection of the best resume for a given job context."""
    try:
        return await manager.select_best_resume(db=db, context=request.context)
    except Exception as exc:
        logger.error("Smart resume selection failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Resume selection failed: {exc}"
        )


@router.post("/select-for-field", response_model=Optional[FileResponse])
async def select_file_for_field(
    request: FieldSelectRequest,
    db: AsyncSession = Depends(get_db)
):
    """Map a form field label to the best matching file in the registry."""
    try:
        return await manager.select_file_for_upload(db=db, field_label=request.field_label)
    except Exception as exc:
        logger.error("File selection for field failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"File selection failed: {exc}"
        )


@router.post("/scan", response_model=List[FileResponse])
async def scan_directory(
    request: ScanDirectoryRequest,
    db: AsyncSession = Depends(get_db)
):
    """Scan a local directory and auto-register discovered files."""
    try:
        return await manager.scan_directory(db=db, directory_path=request.directory)
    except NotADirectoryError as nde:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(nde)
        )
    except Exception as exc:
        logger.error("Directory scan failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Directory scan failed: {exc}"
        )
