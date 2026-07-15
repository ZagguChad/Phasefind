"""
Memory Module — POMpil Personal Agent.

Provides persistent, semantically searchable memory storage.
Memories are stored in both SQLite (structured) and ChromaDB (vector search).
"""

from app.modules.memory.engine import MemoryEngine
from app.modules.memory.models import MemoryEntry
from app.modules.memory.schemas import (
    MemoryCategory,
    MemoryCreate,
    MemoryResponse,
    MemorySearchResult,
    MemoryUpdate,
)

__all__ = [
    "MemoryEngine",
    "MemoryEntry",
    "MemoryCategory",
    "MemoryCreate",
    "MemoryUpdate",
    "MemoryResponse",
    "MemorySearchResult",
]
