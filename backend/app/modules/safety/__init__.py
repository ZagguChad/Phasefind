"""
Safety Module — POMpil Personal Agent.

Ensures no form submission happens without explicit user approval.
Reviews proposed answers, flags low-confidence fields, and manages
the approval workflow.
"""

from app.modules.safety.reviewer import SafetyReviewer
from app.modules.safety.schemas import (
    FieldAnswer,
    SubmissionReview,
)

__all__ = [
    "SafetyReviewer",
    "FieldAnswer",
    "SubmissionReview",
]
