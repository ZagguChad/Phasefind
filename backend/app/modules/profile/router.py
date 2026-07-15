"""
Profile API Router
===================

Exposes endpoints for profile management, setup wizard, and import/export.
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.modules.profile.manager import ProfileManager
from app.modules.profile.schemas import (
    ProfileCreate,
    ProfileField,
    ProfileImportRequest,
    ProfileResponse,
    ProfileUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter()
manager = ProfileManager()


@router.post("/setup", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
async def setup_profile(
    data: ProfileCreate,
    db: AsyncSession = Depends(get_db)
):
    """Initial setup wizard for creating the user profile."""
    try:
        return await manager.create_profile(db=db, data=data)
    except Exception as exc:
        logger.error("Failed to setup profile: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to setup profile: {exc}"
        )


@router.get("/", response_model=ProfileResponse)
async def get_profile(
    db: AsyncSession = Depends(get_db)
):
    """Retrieve the sole user profile."""
    profile = await manager.get_profile(db=db)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete the setup first."
        )
    return profile


@router.put("/", response_model=ProfileResponse)
async def update_profile(
    data: ProfileUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update multiple fields of the user profile."""
    profile = await manager.bulk_update(db=db, data=data)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete the setup first."
        )
    return profile


@router.patch("/field", response_model=ProfileResponse)
async def update_profile_field(
    data: ProfileField,
    db: AsyncSession = Depends(get_db)
):
    """Update a single field of the user profile."""
    try:
        profile = await manager.update_field(
            db=db,
            field_name=data.field_name,
            value=data.value
        )
        if not profile:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Profile not found. Please complete the setup first."
            )
        return profile
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err)
        )
    except Exception as exc:
        logger.error("Failed to update profile field: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update field: {exc}"
        )


@router.post("/export", response_model=Dict[str, Any])
async def export_profile(
    db: AsyncSession = Depends(get_db)
):
    """Export the profile as a flat JSON dictionary."""
    try:
        return await manager.export_profile(db=db)
    except Exception as exc:
        logger.error("Failed to export profile: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export profile: {exc}"
        )


@router.post("/import", response_model=ProfileResponse)
async def import_profile(
    request: ProfileImportRequest,
    db: AsyncSession = Depends(get_db)
):
    """Import a profile from a dictionary, overwriting existing fields."""
    try:
        return await manager.import_profile(db=db, data=request.data)
    except Exception as exc:
        logger.error("Failed to import profile: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to import profile: {exc}"
        )


@router.post("/sync-memory", status_code=status.HTTP_200_OK)
async def sync_profile_to_memory(
    db: AsyncSession = Depends(get_db)
):
    """Sync all profile fields to semantic memories for vector search matching."""
    profile = await manager.get_profile(db=db)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found. Please complete setup first."
        )
    
    from app.modules.memory.engine import MemoryEngine
    from app.modules.memory.schemas import MemoryCreate
    
    mem_engine = MemoryEngine()
    
    # Iterate over all non-null fields and store them as memories
    synced_count = 0
    profile_dict = profile.model_dump()
    
    items = []
    for key, value in profile_dict.items():
        if key in ("id", "created_at", "updated_at"):
            continue
        if value is None:
            continue
            
        # Format string value
        import json
        if isinstance(value, (list, dict)):
            val_str = json.dumps(value)
        else:
            val_str = str(value)
            
        items.append(
            MemoryCreate(
                key=key,
                value=val_str,
                category="personal" if key in ("name", "age", "gender", "date_of_birth", "address", "city", "state", "country", "zip_code", "phone", "email") else "professional",
                metadata={"source": "profile_sync"}
            )
        )
        
    try:
        await mem_engine.bulk_store(db=db, items=items)
        return {"status": "success", "synced_fields": len(items)}
    except Exception as exc:
        logger.error("Sync to memory failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Sync to memory failed: {exc}"
        )
