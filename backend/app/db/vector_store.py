"""
Vector Store — ChromaDB Persistent Wrapper
===========================================

Provides an async-compatible wrapper around the local ChromaDB vector database,
matching the API expected by the Memory and Knowledge modules.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.api.types import Documents, Embeddings, EmbeddingFunction

from app.config import get_settings
from app.core.embedding_client import get_embedding_client

logger = logging.getLogger(__name__)


class LocalEmbeddingFunction(EmbeddingFunction):
    """Bridges ChromaDB with our custom EmbeddingClient singleton."""

    def __init__(self) -> None:
        self.client = get_embedding_client()

    def __call__(self, input: Documents) -> Embeddings:
        """Embed a list of strings using the Sentence Transformers singleton."""
        return self.client.encode(input)


class VectorStore:
    """Interface to a specific local ChromaDB collection."""

    def __init__(self, collection_name: str) -> None:
        settings = get_settings()
        self.client = chromadb.PersistentClient(path=str(settings.chroma_path))
        self.embedding_fn = LocalEmbeddingFunction()
        self.collection_name = collection_name
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"}
        )
        logger.debug("ChromaDB VectorStore collection '%s' initialised", collection_name)

    async def add(self, id: str, document: str, metadata: Dict[str, Any]) -> None:
        """Add a single item to the collection."""
        self.collection.add(
            ids=[id],
            documents=[document],
            metadatas=[metadata]
        )
        logger.debug("Added item %s to collection %s", id, self.collection_name)

    async def query(
        self, query_text: str, n_results: int = 5, where: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Query the collection for semantically similar items."""
        results = self.collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where=where
        )
        
        # Return structured results
        if not results or not results.get("ids") or len(results["ids"][0]) == 0:
            return {"ids": [], "documents": [], "metadatas": [], "distances": []}

        return {
            "ids": results["ids"][0],
            "documents": results["documents"][0],
            "metadatas": results["metadatas"][0],
            "distances": results["distances"][0] if results.get("distances") else [0.0] * len(results["ids"][0])
        }

    async def delete(self, id: str) -> None:
        """Delete an item by ID from the collection."""
        self.collection.delete(ids=[id])
        logger.debug("Deleted item %s from collection %s", id, self.collection_name)

    async def update(self, id: str, document: str, metadata: Dict[str, Any]) -> None:
        """Update an item in the collection."""
        self.collection.update(
            ids=[id],
            documents=[document],
            metadatas=[metadata]
        )
        logger.debug("Updated item %s in collection %s", id, self.collection_name)

    async def clear(self) -> None:
        """Delete all items in this collection."""
        all_ids = self.collection.get()["ids"]
        if all_ids:
            self.collection.delete(ids=all_ids)
            logger.info("Cleared collection %s", self.collection_name)


# Singleton accessor
_vector_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """Return the global VectorStore singleton (default: pompil_memories)."""
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore("pompil_memories")
    return _vector_store

