"""
MemoryEngine — core logic for the Memory module.

Provides dual-storage (SQLite + ChromaDB) memory operations with
semantic search powered by the shared ``VectorStore`` abstraction.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.embedding_client import EmbeddingClient
from app.db.vector_store import VectorStore
from app.modules.memory.models import MemoryEntry
from app.modules.memory.schemas import (
    MemoryCategory,
    MemoryCreate,
    MemorySearchResult,
    MemoryUpdate,
)

logger = logging.getLogger(__name__)

# ChromaDB collection used by the memory module
_COLLECTION_NAME = "pompil_memories"


class MemoryEngine:
    """Manages memory storage, retrieval, and semantic search.

    Every public method expects an ``AsyncSession`` to be supplied by
    the caller (typically via FastAPI's ``Depends(get_db)``).

    Vector embeddings are maintained in a ChromaDB collection so that
    natural-language queries can recall relevant memories.
    """

    def __init__(self) -> None:
        self._vector_store = VectorStore(collection_name=_COLLECTION_NAME)
        self._embedding_client = EmbeddingClient()

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _serialise_metadata(metadata: dict[str, Any] | None) -> str | None:
        """Convert a metadata dict to a JSON string for SQLite storage."""
        if metadata is None:
            return None
        return json.dumps(metadata, default=str)

    @staticmethod
    def _deserialise_metadata(raw: str | None) -> dict[str, Any] | None:
        """Parse a stored JSON string back to a dict."""
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            logger.warning("Failed to deserialise metadata: %s", raw)
            return None

    def _build_document_text(self, key: str, value: str, category: str) -> str:
        """Build a single text blob used for embedding."""
        return f"[{category}] {key}: {value}"

    def _row_to_search_result(
        self, row: MemoryEntry, confidence: float
    ) -> MemorySearchResult:
        return MemorySearchResult(
            id=row.id,
            key=row.key,
            value=row.value,
            category=row.category,
            confidence=round(confidence, 4),
            metadata=self._deserialise_metadata(row.metadata_json),
        )

    # ── Core Operations ──────────────────────────────────────────────────

    async def store(
        self,
        db: AsyncSession,
        *,
        key: str,
        value: str,
        category: MemoryCategory | str = MemoryCategory.PERSONAL,
        metadata: dict[str, Any] | None = None,
    ) -> MemoryEntry:
        """Store a new memory in SQLite and ChromaDB.

        Args:
            db:       Active async database session.
            key:      Short label for the memory.
            value:    Content to memorise.
            category: Memory category bucket.
            metadata: Optional extra metadata dict.

        Returns:
            The newly created ``MemoryEntry`` ORM instance.
        """
        cat = category.value if isinstance(category, MemoryCategory) else category

        entry = MemoryEntry(
            key=key,
            value=value,
            category=cat,
            metadata_json=self._serialise_metadata(metadata),
        )
        db.add(entry)
        await db.flush()  # populate entry.id

        # Embed into vector store
        doc_text = self._build_document_text(key, value, cat)
        try:
            await self._vector_store.add(
                id=entry.id,
                document=doc_text,
                metadata={"key": key, "category": cat},
            )
        except Exception:
            logger.exception("Vector store add failed for memory %s", entry.id)

        await db.commit()
        await db.refresh(entry)
        logger.info("Stored memory %s (key=%s, category=%s)", entry.id, key, cat)
        return entry

    async def recall(
        self,
        db: AsyncSession,
        *,
        query: str,
        category: str | None = None,
        n_results: int = 5,
    ) -> list[MemorySearchResult]:
        """Semantically recall memories matching a natural-language query.

        Args:
            db:        Active async database session.
            query:     Free-text search query.
            category:  Optional category filter.
            n_results: Maximum number of results.

        Returns:
            A list of ``MemorySearchResult`` sorted by relevance.
        """
        where_filter: dict[str, str] | None = None
        if category:
            where_filter = {"category": category}

        try:
            results = await self._vector_store.query(
                query_text=query,
                n_results=n_results,
                where=where_filter,
            )
        except Exception:
            logger.exception("Vector store query failed")
            return []

        if not results or not results.get("ids"):
            return []

        ids: list[str] = results["ids"]
        distances: list[float] = results.get("distances", [])

        # Fetch full rows from SQLite
        stmt = select(MemoryEntry).where(MemoryEntry.id.in_(ids))
        rows_result = await db.execute(stmt)
        rows_by_id: dict[str, MemoryEntry] = {
            r.id: r for r in rows_result.scalars().all()
        }

        search_results: list[MemorySearchResult] = []
        for idx, mem_id in enumerate(ids):
            row = rows_by_id.get(mem_id)
            if row is None:
                continue
            # Convert distance to a 0-1 confidence score
            dist = distances[idx] if idx < len(distances) else 1.0
            confidence = max(0.0, 1.0 - dist)
            search_results.append(self._row_to_search_result(row, confidence))

        search_results.sort(key=lambda r: r.confidence, reverse=True)
        return search_results

    async def update(
        self,
        db: AsyncSession,
        *,
        memory_id: str,
        data: MemoryUpdate,
    ) -> MemoryEntry | None:
        """Update an existing memory in both SQLite and ChromaDB.

        Returns:
            The updated ``MemoryEntry``, or ``None`` if not found.
        """
        stmt = select(MemoryEntry).where(MemoryEntry.id == memory_id)
        result = await db.execute(stmt)
        entry = result.scalar_one_or_none()
        if entry is None:
            return None

        update_fields = data.model_dump(exclude_unset=True)
        if "metadata" in update_fields:
            update_fields["metadata_json"] = self._serialise_metadata(
                update_fields.pop("metadata")
            )

        for field, value in update_fields.items():
            if hasattr(entry, field):
                setattr(entry, field, value)

        # Re-embed if content changed
        if "key" in update_fields or "value" in update_fields:
            doc_text = self._build_document_text(
                entry.key, entry.value, entry.category
            )
            try:
                await self._vector_store.update(
                    id=memory_id,
                    document=doc_text,
                    metadata={"key": entry.key, "category": entry.category},
                )
            except Exception:
                logger.exception(
                    "Vector store update failed for memory %s", memory_id
                )

        await db.commit()
        await db.refresh(entry)
        logger.info("Updated memory %s", memory_id)
        return entry

    async def delete(
        self,
        db: AsyncSession,
        *,
        memory_id: str,
    ) -> bool:
        """Delete a memory from both SQLite and ChromaDB.

        Returns:
            ``True`` if the entry existed and was deleted, ``False`` otherwise.
        """
        stmt = select(MemoryEntry).where(MemoryEntry.id == memory_id)
        result = await db.execute(stmt)
        entry = result.scalar_one_or_none()
        if entry is None:
            return False

        await db.delete(entry)

        try:
            await self._vector_store.delete(id=memory_id)
        except Exception:
            logger.exception(
                "Vector store delete failed for memory %s", memory_id
            )

        await db.commit()
        logger.info("Deleted memory %s", memory_id)
        return True

    async def get_by_id(
        self,
        db: AsyncSession,
        *,
        memory_id: str,
    ) -> MemoryEntry | None:
        """Retrieve a single memory entry by ID."""
        stmt = select(MemoryEntry).where(MemoryEntry.id == memory_id)
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all(
        self,
        db: AsyncSession,
        *,
        category: str | None = None,
    ) -> list[MemoryEntry]:
        """Return all memory entries, optionally filtered by category.

        Args:
            db:       Active async database session.
            category: Optional category filter.

        Returns:
            A list of ``MemoryEntry`` instances ordered by ``created_at`` desc.
        """
        stmt = select(MemoryEntry).order_by(MemoryEntry.created_at.desc())
        if category:
            stmt = stmt.where(MemoryEntry.category == category)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def search(
        self,
        db: AsyncSession,
        *,
        natural_language_query: str,
        n_results: int = 10,
    ) -> list[MemorySearchResult]:
        """Semantic search across *all* memory categories.

        This is a convenience wrapper around :meth:`recall` without
        a category filter.
        """
        return await self.recall(
            db, query=natural_language_query, n_results=n_results
        )

    async def get_for_field(
        self,
        db: AsyncSession,
        *,
        field_label: str,
        field_type: str = "text",
    ) -> MemorySearchResult | None:
        """Return the best matching memory for a form field.

        Args:
            db:          Active async database session.
            field_label: The label of the form field (e.g. ``"Email Address"``).
            field_type:  The HTML input type (e.g. ``"email"``, ``"tel"``).

        Returns:
            The highest-confidence ``MemorySearchResult``, or ``None``.
        """
        query = f"{field_label} ({field_type})"
        results = await self.recall(db, query=query, n_results=1)
        return results[0] if results else None

    async def bulk_store(
        self,
        db: AsyncSession,
        *,
        items: list[MemoryCreate],
    ) -> list[MemoryEntry]:
        """Create or update multiple memories in a single transaction.

        For each item, if a memory with the same ``key`` and ``category``
        already exists it is updated; otherwise a new entry is created.

        Returns:
            A list of the created/updated ``MemoryEntry`` instances.
        """
        results: list[MemoryEntry] = []

        for item in items:
            cat = (
                item.category.value
                if isinstance(item.category, MemoryCategory)
                else item.category
            )

            # Check for existing entry
            stmt = select(MemoryEntry).where(
                MemoryEntry.key == item.key,
                MemoryEntry.category == cat,
            )
            existing_result = await db.execute(stmt)
            existing = existing_result.scalar_one_or_none()

            if existing is not None:
                existing.value = item.value
                existing.metadata_json = self._serialise_metadata(item.metadata)
                doc_text = self._build_document_text(
                    existing.key, existing.value, existing.category
                )
                try:
                    await self._vector_store.update(
                        id=existing.id,
                        document=doc_text,
                        metadata={"key": existing.key, "category": cat},
                    )
                except Exception:
                    logger.exception(
                        "Vector store update failed for memory %s",
                        existing.id,
                    )
                results.append(existing)
            else:
                entry = await self.store(
                    db,
                    key=item.key,
                    value=item.value,
                    category=cat,
                    metadata=item.metadata,
                )
                results.append(entry)

        await db.commit()
        logger.info("Bulk stored %d memories", len(results))
        return results
