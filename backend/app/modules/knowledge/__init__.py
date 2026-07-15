"""
Knowledge Module — POMpil Personal Agent.

Maintains a Q&A knowledge base that learns from user interactions
and form submissions. Entries are semantically searchable via ChromaDB.
"""

from app.modules.knowledge.base import KnowledgeBase
from app.modules.knowledge.models import KnowledgeEntry
from app.modules.knowledge.schemas import (
    KnowledgeCreate,
    KnowledgeResponse,
    KnowledgeSearchResult,
    KnowledgeUpdate,
)

__all__ = [
    "KnowledgeBase",
    "KnowledgeEntry",
    "KnowledgeCreate",
    "KnowledgeUpdate",
    "KnowledgeResponse",
    "KnowledgeSearchResult",
]
