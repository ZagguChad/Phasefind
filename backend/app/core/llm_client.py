"""
LLM Client — Async Ollama Wrapper
==================================

Provides a high-level async interface to the local Ollama server.
Supports chat, streaming chat, chain-of-thought reasoning, answer
generation from memory context, and text classification.

Key design decisions:
- Singleton pattern via ``get_llm_client()`` for resource efficiency.
- Retry logic with exponential backoff (via tenacity).
- Qwen3 ``/think`` and ``/no_think`` tag support through a boolean flag.
- All public methods are fully async.
"""

from __future__ import annotations

import logging
from typing import Any, AsyncIterator

from ollama import AsyncClient, ResponseError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
    before_sleep_log,
)

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------

class LLMConnectionError(Exception):
    """Raised when the Ollama server is unreachable."""


class LLMTimeoutError(Exception):
    """Raised when an Ollama request exceeds the configured timeout."""


class LLMError(Exception):
    """Generic wrapper for unexpected LLM errors."""


# ---------------------------------------------------------------------------
# Retry decorator factory
# ---------------------------------------------------------------------------

def _build_retry_decorator(settings: Settings):
    """Build a tenacity retry decorator from application settings."""
    return retry(
        retry=retry_if_exception_type((ConnectionError, TimeoutError, OSError)),
        stop=stop_after_attempt(settings.ollama_max_retries),
        wait=wait_exponential(
            multiplier=settings.ollama_retry_base_delay,
            min=settings.ollama_retry_base_delay,
            max=30,
        ),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )


# ---------------------------------------------------------------------------
# LLM Client
# ---------------------------------------------------------------------------

class LLMClient:
    """Async wrapper around the Ollama Python SDK.

    Parameters
    ----------
    settings : Settings
        Application settings instance (injected for testability).
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._client = AsyncClient(
            host=self._settings.ollama_base_url,
            timeout=self._settings.ollama_timeout,
        )
        self._model = self._settings.ollama_model
        self._retry = _build_retry_decorator(self._settings)
        logger.info(
            "LLMClient initialised — model=%s  base_url=%s",
            self._model,
            self._settings.ollama_base_url,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _wrap_thinking(content: str, *, enable_thinking: bool) -> str:
        """Prepend Qwen3 thinking control tags when needed.

        Parameters
        ----------
        content : str
            The user or system message content.
        enable_thinking : bool
            If *True*, prepend ``/think``; if *False*, prepend ``/no_think``.

        Returns
        -------
        str
            The (possibly prefixed) content string.
        """
        tag = "/think" if enable_thinking else "/no_think"
        return f"{tag}\n{content}"

    def _prepare_messages(
        self,
        messages: list[dict[str, str]],
        *,
        enable_thinking: bool = False,
        system_prompt: str | None = None,
    ) -> list[dict[str, str]]:
        """Build the final message list sent to Ollama.

        - Optionally injects a system prompt at position 0.
        - Applies thinking-control tags to the **last user message**.
        """
        prepared: list[dict[str, str]] = []

        if system_prompt:
            prepared.append({"role": "system", "content": system_prompt})

        prepared.extend(messages)

        # Apply thinking tag to the last user message
        for msg in reversed(prepared):
            if msg["role"] == "user":
                msg["content"] = self._wrap_thinking(
                    msg["content"], enable_thinking=enable_thinking
                )
                break

        return prepared

    async def _call_with_retry(self, coro_factory, *args: Any, **kwargs: Any) -> Any:
        """Execute an async callable with retry logic.

        Parameters
        ----------
        coro_factory : callable
            A callable that returns a coroutine (e.g. ``self._client.chat``).

        Returns
        -------
        Any
            The response from Ollama.

        Raises
        ------
        LLMConnectionError
            If the server cannot be reached after all retries.
        LLMTimeoutError
            If the request timed out after all retries.
        LLMError
            For any other unexpected error.
        """
        @self._retry
        async def _inner():
            return await coro_factory(*args, **kwargs)

        try:
            return await _inner()
        except (ConnectionError, OSError) as exc:
            logger.error("Ollama connection failed after retries: %s", exc)
            raise LLMConnectionError(
                f"Cannot reach Ollama at {self._settings.ollama_base_url}: {exc}"
            ) from exc
        except TimeoutError as exc:
            logger.error("Ollama request timed out after retries: %s", exc)
            raise LLMTimeoutError(
                f"Ollama request timed out after {self._settings.ollama_timeout}s: {exc}"
            ) from exc
        except ResponseError as exc:
            logger.error("Ollama API error: %s", exc)
            raise LLMError(f"Ollama API error: {exc}") from exc
        except Exception as exc:
            logger.error("Unexpected LLM error: %s", exc, exc_info=True)
            raise LLMError(f"Unexpected error: {exc}") from exc

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        enable_thinking: bool = False,
        system_prompt: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> str:
        """Send a multi-turn chat and return the assistant's text reply.

        Parameters
        ----------
        messages : list[dict]
            Chat history in ``[{"role": "user", "content": "..."}]`` format.
        model : str, optional
            Override the default model for this call.
        enable_thinking : bool
            If *True*, Qwen3 ``/think`` mode is activated.
        system_prompt : str, optional
            Optional system prompt injected at position 0.
        temperature : float
            Sampling temperature (0.0 – 2.0).
        max_tokens : int, optional
            Maximum tokens to generate.

        Returns
        -------
        str
            The assistant's response text.
        """
        prepared = self._prepare_messages(
            messages,
            enable_thinking=enable_thinking,
            system_prompt=system_prompt,
        )

        options: dict[str, Any] = {"temperature": temperature}
        if max_tokens is not None:
            options["num_predict"] = max_tokens

        response = await self._call_with_retry(
            self._client.chat,
            model=model or self._model,
            messages=prepared,
            options=options,
            **kwargs,
        )

        content: str = response.message.content  # type: ignore[union-attr]
        logger.debug(
            "chat() completed — tokens_eval=%s",
            getattr(response, "eval_count", "N/A"),
        )
        return content

    async def chat_stream(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        enable_thinking: bool = False,
        system_prompt: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        **kwargs: Any,
    ) -> AsyncIterator[str]:
        """Stream a chat response token-by-token.

        Yields
        ------
        str
            Individual text chunks as they arrive.
        """
        prepared = self._prepare_messages(
            messages,
            enable_thinking=enable_thinking,
            system_prompt=system_prompt,
        )

        options: dict[str, Any] = {"temperature": temperature}
        if max_tokens is not None:
            options["num_predict"] = max_tokens

        try:
            stream = await self._client.chat(
                model=model or self._model,
                messages=prepared,
                stream=True,
                options=options,
                **kwargs,
            )
            async for chunk in stream:  # type: ignore[union-attr]
                token: str = chunk.message.content  # type: ignore[union-attr]
                if token:
                    yield token
        except (ConnectionError, OSError) as exc:
            logger.error("Stream connection error: %s", exc)
            raise LLMConnectionError(str(exc)) from exc
        except TimeoutError as exc:
            logger.error("Stream timeout: %s", exc)
            raise LLMTimeoutError(str(exc)) from exc
        except Exception as exc:
            logger.error("Stream error: %s", exc, exc_info=True)
            raise LLMError(str(exc)) from exc

    async def reason(
        self,
        question: str,
        *,
        context: str = "",
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int | None = None,
    ) -> str:
        """Use chain-of-thought prompting with Qwen3 ``/think`` mode.

        The model is instructed to reason step-by-step before producing
        a final answer enclosed in ``<answer>`` tags.

        Parameters
        ----------
        question : str
            The question or problem to reason about.
        context : str
            Optional supporting context (e.g. memory snippets).

        Returns
        -------
        str
            The full response (including thinking trace and answer).
        """
        system = (
            "You are a careful reasoning assistant. "
            "Think step-by-step before answering. "
            "First, lay out your reasoning inside <reasoning>...</reasoning> tags. "
            "Then, give your final answer inside <answer>...</answer> tags."
        )

        user_content = question
        if context:
            user_content = (
                f"Context:\n{context}\n\n"
                f"Question:\n{question}"
            )

        messages = [{"role": "user", "content": user_content}]

        logger.info("reason() called — question length=%d", len(question))
        return await self.chat(
            messages,
            model=model,
            enable_thinking=True,
            system_prompt=system,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    async def generate_answer(
        self,
        question: str,
        memory_context: str,
        *,
        model: str | None = None,
        temperature: float = 0.5,
        max_tokens: int | None = None,
    ) -> str:
        """Generate a professional answer using retrieved memory context.

        Parameters
        ----------
        question : str
            The user's question.
        memory_context : str
            Relevant memory / knowledge snippets to ground the answer.

        Returns
        -------
        str
            A well-structured, professional answer.
        """
        system = (
            "You are POMpil, a helpful personal AI assistant. "
            "Answer the user's question using ONLY the provided context. "
            "If the context does not contain enough information, say so honestly. "
            "Be concise, accurate, and professional. "
            "Do not fabricate information beyond the given context."
        )

        user_content = (
            f"### Context\n{memory_context}\n\n"
            f"### Question\n{question}\n\n"
            "Please provide a clear, well-structured answer."
        )

        messages = [{"role": "user", "content": user_content}]

        logger.info(
            "generate_answer() — question=%r  context_len=%d",
            question[:80],
            len(memory_context),
        )
        return await self.chat(
            messages,
            model=model,
            enable_thinking=False,
            system_prompt=system,
            temperature=temperature,
            max_tokens=max_tokens,
        )

    async def classify(
        self,
        text: str,
        categories: list[str],
        *,
        model: str | None = None,
        temperature: float = 0.1,
    ) -> str:
        """Classify text into one of the provided categories.

        Parameters
        ----------
        text : str
            The text to classify.
        categories : list[str]
            Possible category labels.

        Returns
        -------
        str
            The predicted category (one of ``categories``).
        """
        categories_str = ", ".join(f'"{c}"' for c in categories)
        system = (
            "You are a precise text classifier. "
            f"Classify the following text into exactly ONE of these categories: [{categories_str}]. "
            "Respond with ONLY the category name — no explanation, no punctuation, no extra text."
        )

        messages = [{"role": "user", "content": text}]

        logger.info(
            "classify() — text=%r  categories=%s",
            text[:60],
            categories_str,
        )

        result = await self.chat(
            messages,
            model=model,
            enable_thinking=False,
            system_prompt=system,
            temperature=temperature,
            max_tokens=50,
        )

        # Normalise: strip whitespace and try to match to a known category
        result_clean = result.strip().strip('"').strip("'")
        for cat in categories:
            if cat.lower() == result_clean.lower():
                return cat

        logger.warning(
            "classify() returned unexpected value %r; returning raw result", result_clean
        )
        return result_clean

    async def healthcheck(self) -> bool:
        """Return *True* if the Ollama server is reachable."""
        try:
            await self._client.list()
            return True
        except Exception as exc:
            logger.warning("Ollama healthcheck failed: %s", exc)
            return False


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------

_llm_client: LLMClient | None = None


def get_llm_client(settings: Settings | None = None) -> LLMClient:
    """Return (or create) the global LLMClient singleton.

    Parameters
    ----------
    settings : Settings, optional
        Override settings (mainly useful in tests).

    Returns
    -------
    LLMClient
    """
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient(settings)
    return _llm_client
