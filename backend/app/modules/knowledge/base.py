"""
KnowledgeBase — core logic for the Knowledge module.

Manages Q&A entries in SQLite with parallel vector embeddings in ChromaDB
for semantic retrieval.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from sqlalchemy import select, update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.embedding_client import EmbeddingClient
from app.db.vector_store import VectorStore
from app.modules.knowledge.models import KnowledgeEntry
from app.modules.knowledge.schemas import (
    KnowledgeCreate,
    KnowledgeSearchResult,
    KnowledgeUpdate,
)

logger = logging.getLogger(__name__)

_COLLECTION_NAME = "pompil_knowledge"


class KnowledgeBase:
    """Manages the Q&A knowledge store with semantic search.

    Every public method expects an ``AsyncSession`` to be supplied by
    the caller via dependency injection.
    """

    def __init__(self) -> None:
        self._vector_store = VectorStore(collection_name=_COLLECTION_NAME)
        self._embedding_client = EmbeddingClient()

    # ── Helpers ──────────────────────────────────────────────────────────

    @staticmethod
    def _serialise_tags(tags: list[str] | None) -> str | None:
        if tags is None:
            return None
        return json.dumps(tags)

    @staticmethod
    def _deserialise_tags(raw: str | None) -> list[str] | None:
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            logger.warning("Failed to deserialise tags: %s", raw)
            return None

    @staticmethod
    def _build_document_text(question: str, answer: str) -> str:
        """Combine Q&A into a single string for embedding."""
        return f"Q: {question}\nA: {answer}"

    def _row_to_search_result(
        self, row: KnowledgeEntry, confidence: float
    ) -> KnowledgeSearchResult:
        return KnowledgeSearchResult(
            id=row.id,
            question=row.question,
            answer=row.answer,
            category=row.category,
            confidence=round(confidence, 4),
            source=row.source,
            times_used=row.times_used,
            tags=self._deserialise_tags(row.tags),
        )

    def _row_to_response(self, row: KnowledgeEntry) -> dict[str, Any]:
        """Convert a SQLAlchemy row to a dict suitable for KnowledgeResponse."""
        return {
            "id": row.id,
            "question": row.question,
            "answer": row.answer,
            "category": row.category,
            "source": row.source,
            "times_used": row.times_used,
            "confidence": row.confidence,
            "tags": self._deserialise_tags(row.tags),
            "created_at": row.created_at,
            "updated_at": row.updated_at,
        }

    # ── Core Operations ──────────────────────────────────────────────────

    async def add_entry(
        self,
        db: AsyncSession,
        *,
        question: str,
        answer: str,
        category: str = "general",
        source: str = "user",
        tags: list[str] | None = None,
    ) -> KnowledgeEntry:
        """Store a new Q&A entry in SQLite and ChromaDB.

        Args:
            db:       Active async database session.
            question: The question text.
            answer:   The answer text.
            category: Category label.
            source:   Origin (``"user"``, ``"generated"``, ``"form_learned"``).
            tags:     Optional list of string tags.

        Returns:
            The newly created ``KnowledgeEntry``.
        """
        entry = KnowledgeEntry(
            question=question,
            answer=answer,
            category=category,
            source=source,
            tags=self._serialise_tags(tags),
        )
        db.add(entry)
        await db.flush()

        doc_text = self._build_document_text(question, answer)
        try:
            await self._vector_store.add(
                id=entry.id,
                document=doc_text,
                metadata={"category": category, "source": source},
            )
        except Exception:
            logger.exception(
                "Vector store add failed for knowledge entry %s", entry.id
            )

        await db.commit()
        await db.refresh(entry)
        logger.info(
            "Added knowledge entry %s (category=%s, source=%s)",
            entry.id,
            category,
            source,
        )
        return entry

    async def search(
        self,
        db: AsyncSession,
        *,
        query: str,
        n_results: int = 5,
        category: str | None = None,
    ) -> list[KnowledgeSearchResult]:
        """Semantically search for Q&A pairs.

        Args:
            db:        Active async database session.
            query:     Natural language search query.
            n_results: Maximum results to return.
            category:  Optional category filter.

        Returns:
            A list of ``KnowledgeSearchResult`` sorted by confidence desc.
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

        stmt = select(KnowledgeEntry).where(KnowledgeEntry.id.in_(ids))
        rows_result = await db.execute(stmt)
        rows_by_id: dict[str, KnowledgeEntry] = {
            r.id: r for r in rows_result.scalars().all()
        }

        search_results: list[KnowledgeSearchResult] = []
        for idx, entry_id in enumerate(ids):
            row = rows_by_id.get(entry_id)
            if row is None:
                continue
            dist = distances[idx] if idx < len(distances) else 1.0
            confidence = max(0.0, 1.0 - dist)
            search_results.append(self._row_to_search_result(row, confidence))

        search_results.sort(key=lambda r: r.confidence, reverse=True)
        return search_results

    async def get_answer(
        self,
        db: AsyncSession,
        *,
        question: str,
    ) -> KnowledgeSearchResult | None:
        """Return the best matching answer for a question.

        Increments ``times_used`` on the matched entry.

        Args:
            db:       Active async database session.
            question: The question to look up.

        Returns:
            The top ``KnowledgeSearchResult``, or ``None`` if no match.
        """
        results = await self.search(db, query=question, n_results=1)
        if not results:
            return None

        best = results[0]
        await self.update_usage(db, entry_id=best.id)
        return best

    async def learn_from_form(
        self,
        db: AsyncSession,
        *,
        question: str,
        answer: str,
        category: str = "form",
        tags: list[str] | None = None,
    ) -> KnowledgeEntry:
        """Store an answer learned from a completed form.

        This is a convenience wrapper around :meth:`add_entry` that sets
        ``source="form_learned"``.
        """
        return await self.add_entry(
            db,
            question=question,
            answer=answer,
            category=category,
            source="form_learned",
            tags=tags,
        )

    async def update_usage(
        self,
        db: AsyncSession,
        *,
        entry_id: str,
    ) -> None:
        """Increment the ``times_used`` counter for an entry.

        Args:
            db:       Active async database session.
            entry_id: ID of the knowledge entry.
        """
        stmt = (
            sa_update(KnowledgeEntry)
            .where(KnowledgeEntry.id == entry_id)
            .values(times_used=KnowledgeEntry.times_used + 1)
        )
        await db.execute(stmt)
        await db.commit()
        logger.debug("Incremented usage for knowledge entry %s", entry_id)

    async def update_entry(
        self,
        db: AsyncSession,
        *,
        entry_id: str,
        data: KnowledgeUpdate,
    ) -> KnowledgeEntry | None:
        """Update an existing knowledge entry.

        Returns:
            The updated ``KnowledgeEntry``, or ``None`` if not found.
        """
        stmt = select(KnowledgeEntry).where(KnowledgeEntry.id == entry_id)
        result = await db.execute(stmt)
        entry = result.scalar_one_or_none()
        if entry is None:
            return None

        update_fields = data.model_dump(exclude_unset=True)

        if "tags" in update_fields:
            update_fields["tags"] = self._serialise_tags(
                update_fields["tags"]
            )

        for field, value in update_fields.items():
            if hasattr(entry, field):
                setattr(entry, field, value)

        # Re-embed if Q or A changed
        if "question" in update_fields or "answer" in update_fields:
            doc_text = self._build_document_text(entry.question, entry.answer)
            try:
                await self._vector_store.update(
                    id=entry_id,
                    document=doc_text,
                    metadata={
                        "category": entry.category,
                        "source": entry.source,
                    },
                )
            except Exception:
                logger.exception(
                    "Vector store update failed for entry %s", entry_id
                )

        await db.commit()
        await db.refresh(entry)
        logger.info("Updated knowledge entry %s", entry_id)
        return entry

    async def delete_entry(
        self,
        db: AsyncSession,
        *,
        entry_id: str,
    ) -> bool:
        """Delete a knowledge entry from both SQLite and ChromaDB.

        Returns:
            ``True`` if the entry existed and was deleted.
        """
        stmt = select(KnowledgeEntry).where(KnowledgeEntry.id == entry_id)
        result = await db.execute(stmt)
        entry = result.scalar_one_or_none()
        if entry is None:
            return False

        await db.delete(entry)

        try:
            await self._vector_store.delete(id=entry_id)
        except Exception:
            logger.exception(
                "Vector store delete failed for entry %s", entry_id
            )

        await db.commit()
        logger.info("Deleted knowledge entry %s", entry_id)
        return True

    async def get_templates(
        self,
        db: AsyncSession,
        *,
        category: str | None = None,
        min_uses: int = 2,
    ) -> list[KnowledgeEntry]:
        """Return frequently used answers (templates).

        Args:
            db:       Active async database session.
            category: Optional category filter.
            min_uses: Minimum ``times_used`` threshold (default 2).

        Returns:
            Entries with ``times_used >= min_uses``, ordered by usage desc.
        """
        stmt = (
            select(KnowledgeEntry)
            .where(KnowledgeEntry.times_used >= min_uses)
            .order_by(KnowledgeEntry.times_used.desc())
        )
        if category:
            stmt = stmt.where(KnowledgeEntry.category == category)
        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_all(
        self,
        db: AsyncSession,
        *,
        category: str | None = None,
    ) -> list[KnowledgeEntry]:
        """Return all knowledge entries, optionally filtered by category."""
        stmt = select(KnowledgeEntry).order_by(
            KnowledgeEntry.created_at.desc()
        )
        if category:
            stmt = stmt.where(KnowledgeEntry.category == category)
        result = await db.execute(stmt)
        return list(result.scalars().all())
