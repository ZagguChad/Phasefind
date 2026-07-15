"""
SafetyReviewer — handles pre-submit form verification and user approval workflow.
=============================================================================

Generates safety summaries, flags low confidence fields, missing required fields,
and manages review approval/rejection/modification states.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from app.config import get_settings
from app.modules.planner.schemas import FormFillingPlan
from app.modules.safety.schemas import SubmissionReview, FieldAnswer, ApprovalStatus

logger = logging.getLogger(__name__)


class SafetyReviewer:
    """Manages form submission reviews, enforcing explicit user consent before submit."""

    _instance: Optional[SafetyReviewer] = None

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super().__new__(cls, *args, **kwargs)
            cls._instance.reviews = {}
        return cls._instance

    def __init__(self) -> None:
        pass

    async def generate_review(
        self,
        plan: FormFillingPlan,
        merged_answers: Dict[str, str]
    ) -> SubmissionReview:
        """Create a comprehensive pre-submit review from the filling plan."""
        review_id = uuid.uuid4().hex
        settings = get_settings()

        answers: List[FieldAnswer] = []
        missing_required = []
        low_confidence_fields = []
        warnings = []
        filled_count = 0

        # Process each resolution
        for r in plan.resolutions:
            field_key = r.field.id or r.field.name
            ans = merged_answers.get(field_key, r.result.answer)
            confidence = r.result.confidence

            # If override is applied, confidence might change, but we keep original or set to 1.0
            is_low_conf = confidence < settings.confidence_threshold
            is_generated = r.result.source == "llm_generated"
            needs_attention = is_low_conf or is_generated

            if ans:
                filled_count += 1
            elif r.field.required:
                missing_required.append(r.field.label or r.field.name)

            if is_low_conf:
                low_confidence_fields.append(r.field.label or r.field.name)

            answers.append(
                FieldAnswer(
                    field_id=field_key,
                    field_label=r.field.label or r.field.name,
                    field_type=r.field.element_type.value,
                    proposed_answer=ans,
                    confidence=confidence,
                    source=r.result.source,
                    needs_attention=needs_attention,
                    reasoning=r.result.reasoning
                )
            )

        # Process unresolved fields (confidence = 0)
        for u in plan.unresolved_fields:
            field_key = u.id or u.name
            ans = merged_answers.get(field_key, "")
            
            if ans:
                filled_count += 1
            elif u.required:
                missing_required.append(u.label or u.name)

            low_confidence_fields.append(u.label or u.name)

            answers.append(
                FieldAnswer(
                    field_id=field_key,
                    field_label=u.label or u.name,
                    field_type=u.element_type.value,
                    proposed_answer=ans,
                    confidence=0.0,
                    source="user_input",
                    needs_attention=True,
                    reasoning="Unresolved field requiring user input."
                )
            )

        # Generate warnings
        if missing_required:
            warnings.append(f"Missing required fields: {', '.join(missing_required)}")
        if low_confidence_fields:
            warnings.append(f"Contains {len(low_confidence_fields)} low-confidence or generated fields that require inspection.")
        if plan.upload_files:
            warnings.append(f"Queued {len(plan.upload_files)} file upload(s). Ensure paths are correct before submitting.")

        review = SubmissionReview(
            review_id=review_id,
            form_url=plan.form_url,
            form_title=plan.form_title,
            answers=answers,
            uploaded_files=plan.upload_files,
            missing_required=missing_required,
            low_confidence_fields=low_confidence_fields,
            warnings=warnings,
            total_fields=plan.total_fields,
            filled_fields=filled_count,
            approval_status=ApprovalStatus.PENDING,
            created_at=datetime.utcnow()
        )

        self.reviews[review_id] = review
        logger.info("Generated submission review %s. Status: PENDING", review_id)
        return review

    def get_review(self, review_id: str) -> Optional[SubmissionReview]:
        """Fetch review record by ID."""
        return self.reviews.get(review_id)

    def get_all_reviews(self) -> List[SubmissionReview]:
        """Retrieve all generated reviews in memory."""
        return list(self.reviews.values())

    async def approve(self, review_id: str) -> bool:
        """Approve the review, allowing submission."""
        review = self.reviews.get(review_id)
        if not review:
            return False
        review.approval_status = ApprovalStatus.APPROVED
        logger.info("Submission review %s APPROVED", review_id)
        return True

    async def reject(self, review_id: str) -> bool:
        """Reject the review, blocking submission."""
        review = self.reviews.get(review_id)
        if not review:
            return False
        review.approval_status = ApprovalStatus.REJECTED
        logger.info("Submission review %s REJECTED", review_id)
        return True

    async def modify(self, review_id: str, changes: Dict[str, str]) -> Optional[SubmissionReview]:
        """Apply manual corrections to proposed answers before approval."""
        review = self.reviews.get(review_id)
        if not review:
            return None

        # Apply changes to the answers list
        for ans in review.answers:
            if ans.field_id in changes:
                ans.proposed_answer = changes[ans.field_id]
                ans.confidence = 1.0  # Setting manually corrected confidence to 100%
                ans.source = "user_input"
                ans.needs_attention = False
                ans.reasoning = "Manually modified during safety review."

        # Recalculate stats
        filled_count = sum(1 for a in review.answers if a.proposed_answer)
        missing_required = []
        for ans in review.answers:
            # We don't have required attribute directly in FieldAnswer, but we can check if it was missing before
            # and still empty
            if not ans.proposed_answer and ans.field_label in review.missing_required:
                missing_required.append(ans.field_label)

        review.missing_required = missing_required
        review.filled_fields = filled_count
        review.approval_status = ApprovalStatus.MODIFIED
        
        # Clear specific warning if resolved
        review.warnings = [w for w in review.warnings if not w.startswith("Missing required fields:")]
        if missing_required:
            review.warnings.append(f"Missing required fields: {', '.join(missing_required)}")

        logger.info("Submission review %s MODIFIED by user", review_id)
        return review
