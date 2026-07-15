"""
Memory API Router
==================

Exposes endpoints for Memory CRUD, semantic search, and bulk operations.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.modules.memory.engine import MemoryEngine
from app.modules.memory.schemas import (
    MemoryCategory,
    MemoryCreate,
    MemoryResponse,
    MemorySearchRequest,
    MemorySearchResult,
    MemoryUpdate,
    MemoryBulkRequest
)

logger = logging.getLogger(__name__)

router = APIRouter()
engine = MemoryEngine()


@router.post("/", response_model=MemoryResponse, status_code=status.HTTP_201_CREATED)
async def create_memory(
    data: MemoryCreate,
    db: AsyncSession = Depends(get_db)
):
    """Store a new memory in both SQLite and ChromaDB."""
    try:
        entry = await engine.store(
            db=db,
            key=data.key,
            value=data.value,
            category=data.category,
            metadata=data.metadata
        )
        return entry
    except Exception as exc:
        logger.error("Failed to create memory: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create memory: {exc}"
        )


@router.get("/", response_model=List[MemoryResponse])
async def list_memories(
    category: Optional[MemoryCategory] = None,
    db: AsyncSession = Depends(get_db)
):
    """Retrieve all memories, optionally filtered by category."""
    try:
        cat_val = category.value if category else None
        return await engine.get_all(db=db, category=cat_val)
    except Exception as exc:
        logger.error("Failed to list memories: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list memories: {exc}"
        )


@router.get("/{memory_id}", response_model=MemoryResponse)
async def get_memory(
    memory_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Retrieve a single memory entry by ID."""
    entry = await engine.get_by_id(db=db, memory_id=memory_id)
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Memory with ID {memory_id} not found."
        )
    return entry


@router.put("/{memory_id}", response_model=MemoryResponse)
async def update_memory(
    memory_id: str,
    data: MemoryUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update an existing memory entry."""
    entry = await engine.update(db=db, memory_id=memory_id, data=data)
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Memory with ID {memory_id} not found."
        )
    return entry


@router.delete("/{memory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_memory(
    memory_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a memory from both SQLite and ChromaDB."""
    deleted = await engine.delete(db=db, memory_id=memory_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Memory with ID {memory_id} not found."
        )


@router.post("/search", response_model=List[MemorySearchResult])
async def search_memories(
    data: MemorySearchRequest,
    db: AsyncSession = Depends(get_db)
):
    """Perform semantic search matching a query."""
    try:
        cat_val = data.category.value if data.category else None
        return await engine.recall(
            db=db,
            query=data.query,
            category=cat_val,
            n_results=data.n_results
        )
    except Exception as exc:
        logger.error("Memory search failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Memory search failed: {exc}"
        )


@router.post("/bulk", response_model=List[MemoryResponse])
async def bulk_store_memories(
    data: MemoryBulkRequest,
    db: AsyncSession = Depends(get_db)
):
    """Bulk create or update memory entries."""
    try:
        # Convert schemas.MemoryBulkItem to schemas.MemoryCreate objects
        items_to_store = []
        for item in data.items:
            items_to_store.append(
                MemoryCreate(
                    key=item.key,
                    value=item.value,
                    category=item.category,
                    metadata=item.metadata
                )
            )
        return await engine.bulk_store(db=db, items=items_to_store)
    except Exception as exc:
        logger.error("Bulk memory store failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Bulk store failed: {exc}"
        )
