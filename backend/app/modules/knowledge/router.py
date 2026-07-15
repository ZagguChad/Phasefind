"""
Knowledge API Router
====================

Exposes endpoints for Knowledge CRUD, semantic search, and form learning.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.modules.knowledge.base import KnowledgeBase
from app.modules.knowledge.schemas import (
    KnowledgeCreate,
    KnowledgeLearnRequest,
    KnowledgeResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResult,
    KnowledgeUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter()
kb = KnowledgeBase()


@router.post("/", response_model=KnowledgeResponse, status_code=status.HTTP_201_CREATED)
async def create_knowledge_entry(
    data: KnowledgeCreate,
    db: AsyncSession = Depends(get_db)
):
    """Create a new Q&A knowledge entry in SQLite and ChromaDB."""
    try:
        entry = await kb.add_entry(
            db=db,
            question=data.question,
            answer=data.answer,
            category=data.category,
            source=data.source,
            tags=data.tags
        )
        # Note: kb._row_to_response is a helper but kb.add_entry returns the KnowledgeEntry
        # Fastapi automatically converts model fields or we can parse it
        return kb._row_to_response(entry)
    except Exception as exc:
        logger.error("Failed to create knowledge entry: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create knowledge entry: {exc}"
        )


@router.get("/", response_model=List[KnowledgeResponse])
async def list_knowledge_entries(
    category: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """List all knowledge entries, optionally filtered by category."""
    try:
        rows = await kb.get_all(db=db, category=category)
        return [kb._row_to_response(r) for r in rows]
    except Exception as exc:
        logger.error("Failed to list knowledge entries: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list knowledge entries: {exc}"
        )


@router.get("/templates", response_model=List[KnowledgeResponse])
async def get_frequently_used_answers(
    category: Optional[str] = None,
    min_uses: int = 2,
    db: AsyncSession = Depends(get_db)
):
    """Retrieve frequently used answers (Q&A templates)."""
    try:
        rows = await kb.get_templates(db=db, category=category, min_uses=min_uses)
        return [kb._row_to_response(r) for r in rows]
    except Exception as exc:
        logger.error("Failed to retrieve templates: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve templates: {exc}"
        )


@router.post("/search", response_model=List[KnowledgeSearchResult])
async def search_knowledge(
    data: KnowledgeSearchRequest,
    db: AsyncSession = Depends(get_db)
):
    """Perform semantic search for Q&A pairs."""
    try:
        return await kb.search(
            db=db,
            query=data.query,
            n_results=data.n_results,
            category=data.category
        )
    except Exception as exc:
        logger.error("Knowledge search failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Knowledge search failed: {exc}"
        )


@router.put("/{entry_id}", response_model=KnowledgeResponse)
async def update_knowledge_entry(
    entry_id: str,
    data: KnowledgeUpdate,
    db: AsyncSession = Depends(get_db)
):
    """Update an existing knowledge entry."""
    entry = await kb.update_entry(db=db, entry_id=entry_id, data=data)
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Knowledge entry with ID {entry_id} not found."
        )
    return kb._row_to_response(entry)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_entry(
    entry_id: str,
    db: AsyncSession = Depends(get_db)
):
    """Delete a knowledge entry from both SQLite and ChromaDB."""
    deleted = await kb.delete_entry(db=db, entry_id=entry_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Knowledge entry with ID {entry_id} not found."
        )


@router.post("/learn", response_model=KnowledgeResponse)
async def learn_from_form_submission(
    data: KnowledgeLearnRequest,
    db: AsyncSession = Depends(get_db)
):
    """Store an answer learned from a completed form."""
    try:
        entry = await kb.learn_from_form(
            db=db,
            question=data.question,
            answer=data.answer,
            category=data.category,
            tags=data.tags
        )
        return kb._row_to_response(entry)
    except Exception as exc:
        logger.error("Failed to learn from form submission: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to learn answer: {exc}"
        )
