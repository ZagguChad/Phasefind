"""
Orchestrator — Coordinates form-filling planning and execution.
================================================================

Manages navigation, form detection, field resolution, safety verification, and submission.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.websocket_manager import get_websocket_manager
from app.modules.browser.controller import get_browser_controller
from app.modules.browser.form_detector import FormDetector
from app.modules.browser.form_filler import FormFiller
from app.modules.browser.schemas import FormField, FormFillingAction, ActionType
from app.modules.decision.engine import DecisionEngine
from app.modules.planner.schemas import (
    FormFillingPlan,
    PlanStep,
    FormSession,
    PlanStatus,
    StepAction,
    StepStatus,
)
from app.modules.safety.reviewer import SafetyReviewer

logger = logging.getLogger(__name__)


class Orchestrator:
    """End-to-end coordinator for form filling sessions."""

    _instance: Optional[Orchestrator] = None

    def __new__(cls, *args, **kwargs):
        """Ensure singleton pattern for orchestrator to maintain session state."""
        if not cls._instance:
            cls._instance = super().__new__(cls, *args, **kwargs)
            cls._instance.sessions = {}
            cls._instance.plans = {}
            cls._instance.detector = FormDetector()
            cls._instance.decision_engine = DecisionEngine()
            cls._instance.filler = FormFiller()
            cls._instance.reviewer = SafetyReviewer()
            cls._instance.ws = get_websocket_manager()
        return cls._instance

    def __init__(self) -> None:
        pass  # State is initialized in __new__

    async def plan_form_filling(self, db: AsyncSession, url: str) -> FormFillingPlan:
        """Navigate to form, detect fields, resolve answers, and draft a plan."""
        plan_id = uuid.uuid4().hex
        logger.info("Creating plan %s for URL: %s", plan_id, url)
        
        # 1. Launch / Navigate browser
        controller = get_browser_controller()
        if not controller.is_alive():
            await controller.launch()
        
        await self._log(plan_id, f"Navigating browser to {url}...")
        await controller.navigate(url)

        # 2. Detect form fields
        await self._log(plan_id, "Scanning page for interactive fields...")
        detection = self.detector.detect(controller.page)
        
        # 3. Resolve answers
        await self._log(plan_id, f"Resolving {len(detection.fields)} fields using user memory...")
        resolutions = await self.decision_engine.resolve_multiple(db, detection.fields)

        # 4. Separate resolved vs unresolved
        unresolved = []
        resolved_resolutions = []
        upload_files = []
        total_confidence = 0.0

        for r in resolutions:
            if r.result.confidence > 0.0:
                resolved_resolutions.append(r)
                total_confidence += r.result.confidence
                if r.field.element_type.value == "file":
                    upload_files.append({
                        "field_id": r.field.id or r.field.name,
                        "file_path": r.result.answer,
                        "file_type": "file"
                    })
            else:
                unresolved.append(r.field)

        avg_confidence = (total_confidence / len(resolved_resolutions)) if resolved_resolutions else 0.0

        plan = FormFillingPlan(
            plan_id=plan_id,
            form_url=url,
            form_title=detection.metadata.title or await controller.get_title(),
            total_fields=len(detection.fields),
            resolutions=resolved_resolutions,
            unresolved_fields=unresolved,
            upload_files=upload_files,
            estimated_confidence=avg_confidence,
            status=PlanStatus.USER_REVIEW
        )

        self.plans[plan_id] = plan
        await self._log(plan_id, f"Plan drafted with {len(resolved_resolutions)} resolved fields. Confidence: {avg_confidence:.2f}")
        return plan

    async def execute_plan(
        self,
        db: AsyncSession,
        plan_id: str,
        overrides: Optional[Dict[str, str]] = None
    ) -> FormSession:
        """Execute the drafted plan, filling forms on the Playwright browser page."""
        plan = self.plans.get(plan_id)
        if not plan:
            raise ValueError(f"Plan not found: {plan_id}")

        session_id = uuid.uuid4().hex
        logger.info("Starting execution session %s for plan %s", session_id, plan_id)

        # Create steps from resolutions
        steps = []
        step_number = 1

        # Apply overrides
        merged_answers = {}
        for r in plan.resolutions:
            field_key = r.field.id or r.field.name
            merged_answers[field_key] = overrides.get(field_key, r.result.answer) if overrides else r.result.answer

        # Create steps
        for r in plan.resolutions:
            field_key = r.field.id or r.field.name
            ans = merged_answers.get(field_key, r.result.answer)
            
            # Map action type
            action_map = {
                "text": StepAction.FILL,
                "textarea": StepAction.FILL,
                "select": StepAction.SELECT,
                "radio": StepAction.SELECT,
                "checkbox": StepAction.CHECK,
                "file": StepAction.UPLOAD
            }
            act = action_map.get(r.field.element_type.value, StepAction.FILL)

            steps.append(
                PlanStep(
                    step_number=step_number,
                    action=act,
                    field_id=field_key,
                    field_label=r.field.label or r.field.name,
                    value=ans,
                    status=StepStatus.PENDING
                )
            )
            step_number += 1

        session = FormSession(
            session_id=session_id,
            plan=plan,
            steps=steps,
            status="executing",
            started_at=datetime.utcnow(),
            logs=[]
        )
        self.sessions[session_id] = session

        # Run filling pipeline in background task to avoid blocking API
        asyncio.create_task(self._run_filling_pipeline(db, session, plan, merged_answers))

        return session

    async def handle_user_input(self, db: AsyncSession, session_id: str, field_id: str, answer: str) -> None:
        """Store user input for unresolved fields and save to Memory base."""
        session = self.sessions.get(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")

        await self._log_session(session_id, f"Received user answer for field '{field_id}': {answer}")
        
        # Save to memory engine
        from app.modules.memory.schemas import MemoryCreate
        from app.modules.memory.models import MemoryEntry
        
        # Try to find field label
        field_label = field_id
        for f in session.plan.unresolved_fields:
            if (f.id or f.name) == field_id:
                field_label = f.label or f.name
                break

        # Save in SQLite memory database
        try:
            await self.memory_engine.store(
                db=db,
                key=field_label,
                value=answer,
                category="preferences",
                metadata={"source": "user_input_fallback", "form_url": session.plan.form_url}
            )
        except Exception as exc:
            logger.error("Failed to store user input in memory: %s", exc)

    async def get_session(self, session_id: str) -> Optional[FormSession]:
        """Fetch active session state."""
        return self.sessions.get(session_id)

    # ── Private Pipeline Execution ───────────────────────────────────────

    async def _run_filling_pipeline(
        self,
        db: AsyncSession,
        session: FormSession,
        plan: FormFillingPlan,
        merged_answers: Dict[str, str]
    ) -> None:
        """Fills fields on the page step-by-step, sending progress reports."""
        controller = get_browser_controller()
        page = controller.page
        session_id = session.session_id

        await self._log_session(session_id, "Beginning automated form filling...")
        session.status = "filling"
        await self._broadcast_progress(session)

        # 1. Fill resolved fields
        for step in session.steps:
            step.status = StepStatus.EXECUTING
            await self._broadcast_progress(session)
            await self._log_session(session_id, f"Executing Step {step.step_number}: {step.action.value} field '{step.field_label}'")

            # Reconstruct FormFillingAction
            target_field = None
            for r in plan.resolutions:
                if (r.field.id or r.field.name) == step.field_id:
                    target_field = r.field
                    break
            
            if not target_field:
                # Search unresolved as fallback
                for u in plan.unresolved_fields:
                    if (u.id or u.name) == step.field_id:
                        target_field = u
                        break

            if not target_field:
                step.status = StepStatus.FAILED
                step.error = "Field selector not found in plan"
                await self._log_session(session_id, f"Error: Field reference lost for {step.field_id}")
                continue

            # Build action
            action_map = {
                StepAction.FILL: ActionType.FILL,
                StepAction.SELECT: ActionType.SELECT,
                StepAction.CHECK: ActionType.CHECK,
                StepAction.UPLOAD: ActionType.UPLOAD
            }
            action = FormFillingAction(
                field=target_field,
                value=step.value,
                action_type=action_map.get(step.action, ActionType.FILL)
            )

            # Attempt filling with retry
            success = False
            for attempt in range(3):
                step.retries = attempt
                fill_res = await self.filler.fill_field(page, action)
                if fill_res.success:
                    success = True
                    break
                await self._log_session(session_id, f"Retry attempt {attempt+1} for '{step.field_label}': {fill_res.error}")
                await asyncio.sleep(0.5)

            if success:
                step.status = StepStatus.COMPLETED
                await self._log_session(session_id, f"Step {step.step_number} completed successfully.")
            else:
                step.status = StepStatus.FAILED
                step.error = "Fill failed after max retries."
                await self._log_session(session_id, f"Step {step.step_number} failed completely.")

        # Check for validation errors
        val_errors = await self.filler.get_validation_errors(page)
        if val_errors:
            await self._log_session(session_id, f"Detected form validation errors: {', '.join(val_errors)}")

        # 2. Trigger Safety Review pre-submit
        await self._log_session(session_id, "Form filled. Generating safety review summary...")
        review = await self.reviewer.generate_review(plan, merged_answers)

        session.status = "waiting_approval"
        await self._broadcast_progress(session)
        
        # Broadcast review_ready to frontend
        await self.ws.broadcast_json({
            "type": "review_ready",
            "review_id": review.review_id,
            "session_id": session_id,
            "form_title": plan.form_title
        })

    async def submit_form(self, db: AsyncSession, session_id: str) -> None:
        """Submit the form after user approval, and trigger post-fill learning."""
        session = self.sessions.get(session_id)
        if not session:
            raise ValueError(f"Session not found: {session_id}")

        controller = get_browser_controller()
        page = controller.page

        await self._log_session(session_id, "User approved submission. Clicking submit button...")
        session.status = "submitting"
        await self._broadcast_progress(session)

        # Attempt to click submit button
        success = await self.filler.click_button(page, "Submit")
        if not success:
            # Fallback choices
            for label in ("Send", "Apply", "Register", "Next", "Confirm"):
                success = await self.filler.click_button(page, label)
                if success:
                    break

        if success:
            await self._log_session(session_id, "Form submitted successfully!")
            session.status = "completed"
            session.completed_at = datetime.utcnow()
            await self._broadcast_progress(session)
            
            # Post-fill learning
            await self._log_session(session_id, "Running post-fill learning...")
            await self._learn_from_session(db, session)
        else:
            await self._log_session(session_id, "Warning: Could not identify or click submit button. Form may need manual submission.")
            session.status = "completed"  # Completed filling, user can click manually
            session.completed_at = datetime.utcnow()
            await self._broadcast_progress(session)

    async def _learn_from_session(self, db: AsyncSession, session: FormSession) -> None:
        """Saves newly filled fields into the knowledge base to learn user preferences."""
        plan = session.plan
        for r in plan.resolutions:
            # Save Q&A to knowledge base
            try:
                await self.kb.learn_from_form(
                    db=db,
                    question=r.field.label or r.field.name,
                    answer=r.result.answer,
                    category="form_learned",
                    tags=[r.field.element_type.value]
                )
            except Exception as exc:
                logger.error("Failed to learn from resolution: %s", exc)

    # ── Helpers ──────────────────────────────────────────────────────────

    async def _log(self, plan_id: str, message: str) -> None:
        """Append log message and stream via websocket."""
        logger.info("[Plan %s] %s", plan_id[:8], message)
        await self.ws.send_log(message, level="INFO")

    async def _log_session(self, session_id: str, message: str) -> None:
        """Append log to a session and stream via websocket."""
        session = self.sessions.get(session_id)
        if session:
            timestamp = datetime.utcnow().strftime("%H:%M:%S")
            session.logs.append(f"[{timestamp}] {message}")
        logger.info("[Session %s] %s", session_id[:8], message)
        await self.ws.send_log(message, level="INFO")

    async def _broadcast_progress(self, session: FormSession) -> None:
        """Broadcast session progress status to all connected websocket clients."""
        total_steps = len(session.steps)
        completed_steps = sum(1 for s in session.steps if s.status == StepStatus.COMPLETED)
        
        await self.ws.broadcast_json({
            "type": "form_progress",
            "session_id": session.session_id,
            "status": session.status,
            "current_step": completed_steps,
            "total_steps": total_steps,
            "logs": session.logs
        })
