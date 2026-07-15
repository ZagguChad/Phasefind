"""
Planner API Router
===================

Exposes endpoints for creating form filling plans, executing plans, providing fallback
user input, and listing session progress.
"""

from __future__ import annotations

import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.modules.planner.orchestrator import Orchestrator
from app.modules.planner.schemas import (
    CancelRequest,
    ExecuteRequest,
    FormFillingPlan,
    FormSession,
    PlanRequest,
    SessionResponse,
    UserInputRequest,
)

logger = logging.getLogger(__name__)

router = APIRouter()
orchestrator = Orchestrator()


@router.post("/plan", response_model=FormFillingPlan, status_code=status.HTTP_201_CREATED)
async def create_plan(
    data: PlanRequest,
    db: AsyncSession = Depends(get_db)
):
    """Scan a form URL and draft a proposed filling plan."""
    try:
        return await orchestrator.plan_form_filling(db=db, url=data.url)
    except Exception as exc:
        logger.error("Failed to draft filling plan: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create plan: {exc}"
        )


@router.post("/execute", response_model=FormSession)
async def execute_filling_plan(
    data: ExecuteRequest,
    db: AsyncSession = Depends(get_db)
):
    """Execute an approved filling plan on the Playwright browser page."""
    try:
        return await orchestrator.execute_plan(db=db, plan_id=data.plan_id, overrides=data.overrides)
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(val_err)
        )
    except Exception as exc:
        logger.error("Failed to execute plan: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Execution failed: {exc}"
        )


@router.post("/user-input", status_code=status.HTTP_200_OK)
async def provide_user_input(
    data: UserInputRequest,
    db: AsyncSession = Depends(get_db)
):
    """Supply answers for unresolved fields during execution fallback."""
    try:
        await orchestrator.handle_user_input(
            db=db,
            session_id=data.session_id,
            field_id=data.field_id,
            answer=data.answer
        )
        return {"status": "success", "message": "User input recorded and memory updated."}
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(val_err)
        )
    except Exception as exc:
        logger.error("Failed to handle user input: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit input: {exc}"
        )


@router.get("/session/{session_id}", response_model=FormSession)
async def get_session_status(session_id: str):
    """Retrieve full details of an execution session by ID."""
    session = await orchestrator.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session with ID {session_id} not found."
        )
    return session


@router.get("/sessions", response_model=List[SessionResponse])
async def list_all_sessions():
    """List all active and historical filling sessions."""
    results = []
    for s_id, sess in orchestrator.sessions.items():
        total_steps = len(sess.steps)
        # completed = steps that are completed
        completed = sum(1 for s in sess.steps if s.status == "completed")
        results.append(
            SessionResponse(
                session_id=s_id,
                status=sess.status,
                current_step=completed,
                total_steps=total_steps,
                completed_at=sess.completed_at,
                logs=sess.logs
            )
        )
    return results


@router.post("/cancel", status_code=status.HTTP_200_OK)
async def cancel_session(data: CancelRequest):
    """Cancel an active form filling session."""
    session = await orchestrator.get_session(data.session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session with ID {data.session_id} not found."
        )
    
    session.status = "cancelled"
    await orchestrator._log_session(data.session_id, "Session cancelled by user request.")
    await orchestrator._broadcast_progress(session)
    return {"status": "success", "message": "Session cancelled."}
