"""
Decision Module — POMpil Personal Agent.

The intelligence core that decides how to answer each form field.
Uses a cascading strategy chain: profile lookup → memory search →
knowledge base → LLM generation → user input.
"""

from app.modules.decision.engine import DecisionEngine
from app.modules.decision.schemas import (
    AnswerResult,
    FieldResolution,
    ResolutionStrategy,
)

__all__ = [
    "DecisionEngine",
    "AnswerResult",
    "FieldResolution",
    "ResolutionStrategy",
]
