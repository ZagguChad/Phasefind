"""
Embedding Client — Sentence-Transformers Wrapper
=================================================

Thread-safe singleton that lazily loads a SentenceTransformer model and
exposes a simple ``encode()`` method returning numpy arrays (or plain
lists) suitable for ChromaDB ingestion.

Design notes:
- The model is loaded **lazily** on first ``encode()`` call so that
  import-time overhead is zero.
- A module-level lock prevents double-loading in concurrent scenarios.
- The client is framework-agnostic; it does not depend on FastAPI.
"""

from __future__ import annotations

import logging
import threading
from typing import Sequence

import numpy as np
from sentence_transformers import SentenceTransformer

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class EmbeddingClient:
    """Thin wrapper around ``sentence_transformers.SentenceTransformer``.

    Parameters
    ----------
    settings : Settings, optional
        Application settings.  Falls back to the global singleton.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._model_name = self._settings.embedding_model
        self._device = self._settings.embedding_device
        self._model: SentenceTransformer | None = None
        self._lock = threading.Lock()
        logger.info(
            "EmbeddingClient created — model=%s  device=%s",
            self._model_name,
            self._device,
        )

    # ------------------------------------------------------------------
    # Lazy model loading
    # ------------------------------------------------------------------

    def _ensure_model(self) -> SentenceTransformer:
        """Load the model if it has not been loaded yet (thread-safe)."""
        if self._model is None:
            with self._lock:
                # Double-check after acquiring the lock
                if self._model is None:
                    logger.info(
                        "Loading embedding model '%s' on device '%s' …",
                        self._model_name,
                        self._device,
                    )
                    self._model = SentenceTransformer(
                        self._model_name,
                        device=self._device,
                    )
                    logger.info(
                        "Embedding model loaded — dimension=%d",
                        self._model.get_sentence_embedding_dimension() or -1,
                    )
        return self._model

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def encode(
        self,
        texts: str | Sequence[str],
        *,
        batch_size: int = 64,
        normalize: bool = True,
        show_progress: bool = False,
    ) -> list[list[float]]:
        """Encode one or more texts into embedding vectors.

        Parameters
        ----------
        texts : str or sequence of str
            Input text(s) to embed.
        batch_size : int
            Encoding batch size.
        normalize : bool
            If *True*, L2-normalise the output vectors.
        show_progress : bool
            Show a tqdm progress bar during encoding.

        Returns
        -------
        list[list[float]]
            A list of embedding vectors (each a list of floats).
        """
        if isinstance(texts, str):
            texts = [texts]

        model = self._ensure_model()

        embeddings: np.ndarray = model.encode(
            list(texts),
            batch_size=batch_size,
            normalize_embeddings=normalize,
            show_progress_bar=show_progress,
        )

        result = embeddings.tolist()
        logger.debug(
            "Encoded %d text(s) → shape=(%d, %d)",
            len(result),
            len(result),
            len(result[0]) if result else 0,
        )
        return result

    def encode_single(self, text: str, **kwargs) -> list[float]:
        """Convenience: encode a single string and return one vector.

        Parameters
        ----------
        text : str
            The input text.

        Returns
        -------
        list[float]
            The embedding vector.
        """
        return self.encode(text, **kwargs)[0]

    @property
    def dimension(self) -> int:
        """Return the embedding dimensionality (loads model if needed)."""
        model = self._ensure_model()
        dim = model.get_sentence_embedding_dimension()
        return int(dim) if dim is not None else 0

    @property
    def model_name(self) -> str:
        """Return the configured model name."""
        return self._model_name


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_embedding_client: EmbeddingClient | None = None
_singleton_lock = threading.Lock()


def get_embedding_client(settings: Settings | None = None) -> EmbeddingClient:
    """Return (or create) the global EmbeddingClient singleton.

    Parameters
    ----------
    settings : Settings, optional
        Override settings (useful in tests).

    Returns
    -------
    EmbeddingClient
    """
    global _embedding_client
    if _embedding_client is None:
        with _singleton_lock:
            if _embedding_client is None:
                _embedding_client = EmbeddingClient(settings)
    return _embedding_client
