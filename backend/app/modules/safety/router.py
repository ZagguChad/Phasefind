"""
Safety API Router
=================

Exposes endpoints for reviewing, approving, rejecting, and modifying form filling answers
prior to submission.
"""

from __future__ import annotations

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status

from app.modules.safety.reviewer import SafetyReviewer
from app.modules.safety.schemas import (
    ApproveRequest,
    ModifyRequest,
    RejectRequest,
    SubmissionReview,
)

logger = logging.getLogger(__name__)

router = APIRouter()
reviewer = SafetyReviewer()


@router.get("/review/{review_id}", response_model=SubmissionReview)
async def get_submission_review(review_id: str):
    """Retrieve details of a specific submission review by ID."""
    review = reviewer.get_review(review_id)
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission review with ID {review_id} not found."
        )
    return review


@router.get("/reviews", response_model=List[SubmissionReview])
async def list_submission_reviews():
    """List all generated submission reviews in memory."""
    return reviewer.get_all_reviews()


@router.post("/approve", status_code=status.HTTP_200_OK)
async def approve_submission(data: ApproveRequest):
    """Approve a review, allowing the associated form session to submit."""
    success = await reviewer.approve(data.review_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission review with ID {data.review_id} not found."
        )
    
    # Trigger submission in the corresponding session
    # Find session ID linked to this review
    # The orchestrator runs this, so we can trigger it in orchestrator
    from app.modules.planner.orchestrator import Orchestrator
    orchestrator = Orchestrator()
    
    session_id = None
    for s_id, sess in orchestrator.sessions.items():
        if sess.plan.plan_id == data.review_id or (hasattr(sess.plan, "plan_id") and sess.plan.plan_id == data.review_id):
            session_id = s_id
            break
            
    # Or match by matching form titles/URLs
    if not session_id:
        for s_id, sess in orchestrator.sessions.items():
            if sess.plan.form_url == reviewer.get_review(data.review_id).form_url:
                session_id = s_id
                break

    if session_id:
        # Trigger actual submit in background
        import asyncio
        from app.db.database import _get_session_factory
        
        async def submit_bg():
            # Create a db session since uvicorn route will finish
            session_factory = _get_session_factory()
            async with session_factory() as db:
                await orchestrator.submit_form(db, session_id)
                
        asyncio.create_task(submit_bg())
        return {"status": "success", "message": "Submission approved and triggered.", "session_id": session_id}
    else:
        logger.warning("Could not find matching session to submit for review_id: %s", data.review_id)
        return {"status": "success", "message": "Review approved. No active filling session found to trigger automatic submit."}


@router.post("/reject", status_code=status.HTTP_200_OK)
async def reject_submission(data: RejectRequest):
    """Reject a review, cancelling the associated form session."""
    success = await reviewer.reject(data.review_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission review with ID {data.review_id} not found."
        )
        
    # Cancel the session in orchestrator
    from app.modules.planner.orchestrator import Orchestrator
    orchestrator = Orchestrator()
    session_id = None
    for s_id, sess in orchestrator.sessions.items():
        if sess.plan.plan_id == data.review_id:
            session_id = s_id
            break
            
    if session_id:
        sess = orchestrator.sessions[session_id]
        sess.status = "cancelled"
        await orchestrator._log_session(session_id, f"Session cancelled: User rejected submission review. Reason: {data.reason}")
        await orchestrator._broadcast_progress(sess)
        
    return {"status": "success", "message": "Submission rejected and form filling cancelled."}


@router.post("/modify", response_model=SubmissionReview)
async def modify_submission_answers(data: ModifyRequest):
    """Apply manual corrections to answers in a review summary."""
    review = await reviewer.modify(data.review_id, data.changes)
    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission review with ID {data.review_id} not found."
        )
        
    # Also update the value of the steps in orchestrator session
    from app.modules.planner.orchestrator import Orchestrator
    orchestrator = Orchestrator()
    session_id = None
    for s_id, sess in orchestrator.sessions.items():
        if sess.plan.plan_id == data.review_id:
            session_id = s_id
            break
            
    if session_id:
        sess = orchestrator.sessions[session_id]
        for step in sess.steps:
            if step.field_id in data.changes:
                step.value = data.changes[step.field_id]
                step.status = "pending"  # Reset status so we can re-fill if needed
        await orchestrator._log_session(session_id, "User updated answers during safety review.")
        
    return review
