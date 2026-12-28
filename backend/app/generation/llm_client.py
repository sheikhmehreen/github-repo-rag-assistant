"""Small HTTP clients for local Ollama and hosted OpenAI-compatible models."""

from __future__ import annotations

import logging
import math
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.generation.errors import (
    LLMConfigError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)


def _seconds(nanoseconds: int | None) -> float | None:
    return None if nanoseconds is None else round(nanoseconds / 1e9, 3)


def retry_after_seconds(value: str | None) -> float | None:
    """Read Retry-After as seconds or an HTTP date; None if unusable."""
    if not value:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            when = parsedate_to_datetime(value)
            seconds = (when - datetime.now(UTC)).total_seconds()
        except (TypeError, ValueError):
            return None
    return max(0.0, seconds) if math.isfinite(seconds) else None


def usage_fields(data: dict[str, Any], *, ollama: bool) -> dict[str, Any]:
    """Token counts and timings reported by the provider, never any text."""
    if ollama:
        return {
            "load_s": _seconds(data.get("load_duration")),
            "prompt_tokens": data.get("prompt_eval_count"),
            "prompt_s": _seconds(data.get("prompt_eval_duration")),
            "answer_tokens": data.get("eval_count"),
            "answer_s": _seconds(data.get("eval_duration")),
        }
    usage = data.get("usage") or {}
    return {
        "prompt_tokens": usage.get("prompt_tokens"),
        "answer_tokens": usage.get("completion_tokens"),
    }


class LLMClient(Protocol):
    def generate(self, system: str, user: str) -> str: ...


class _HttpLLMClient:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        timeout: float,
        retries: int,
        max_output_tokens: int,
        max_retry_wait: float = 20.0,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._retries = retries
        self._max_tokens = max_output_tokens
        self._max_retry_wait = max_retry_wait
        self._api_key = api_key
        self._transport = transport

    def _request(self, payload: dict[str, Any], *, ollama: bool) -> str:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        retryable = (httpx.TimeoutException, httpx.TransportError)
        waited = 0.0
        for attempt in range(self._retries + 1):
            try:
                # Localhost traffic must bypass corporate/system proxies; hosted
                # endpoints keep httpx's normal environment proxy behavior.
                with httpx.Client(
                    timeout=self._timeout,
                    transport=self._transport,
                    trust_env=not ollama,
                ) as client:
                    response = client.post(
                        f"{self._base_url}/api/chat"
                        if ollama
                        else f"{self._base_url}/chat/completions",
                        json=payload,
                        headers=headers,
                    )
                if response.status_code == 429 or response.status_code >= 500:
                    hinted = retry_after_seconds(response.headers.get("Retry-After"))
                    delay = (
                        hinted if hinted is not None else min(0.1 * (2**attempt), 1.0)
                    )
                    if attempt < self._retries and waited + delay <= self._max_retry_wait:
                        time.sleep(delay)
                        waited += delay
                        continue
                    if response.status_code == 429:
                        raise LLMRateLimitError(
                            headers={"Retry-After": str(math.ceil(hinted))}
                            if hinted is not None
                            else None
                        )
                response.raise_for_status()
                try:
                    data = response.json()
                    answer = (
                        data["message"]["content"]
                        if ollama
                        else data["choices"][0]["message"]["content"]
                    )
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    raise LLMResponseError() from exc
                if not isinstance(answer, str) or not answer.strip():
                    raise LLMResponseError()
                logger.info(
                    "llm_usage",
                    extra={"model": self._model, **usage_fields(data, ollama=ollama)},
                )
                return answer.strip()
            except retryable as exc:
                # A slow generation will be just as slow again, so only
                # connection problems are retried.
                slow = isinstance(exc, httpx.ReadTimeout)
                if attempt < self._retries and not slow:
                    time.sleep(min(0.1 * (2**attempt), 1.0))
                    continue
                if isinstance(exc, httpx.TimeoutException):
                    raise LLMTimeoutError() from exc
                raise LLMError() from exc
            except LLMResponseError:
                raise
            except httpx.HTTPStatusError as exc:
                # Avoid passing provider response bodies or secrets into logs/errors.
                raise LLMError() from exc
        raise LLMError()


class OllamaLLMClient(_HttpLLMClient):
    def generate(self, system: str, user: str) -> str:
        return self._request(
            {
                "model": self._model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "options": {"num_predict": self._max_tokens, "temperature": 0.1},
            },
            ollama=True,
        )


class HostedLLMClient(_HttpLLMClient):
    def generate(self, system: str, user: str) -> str:
        extra = {}
        if self._model.startswith("openai/gpt-oss"):
            # Keep hidden reasoning from using up the answer token budget.
            extra["reasoning_effort"] = "low"
        return self._request(
            {
                **extra,
                "model": self._model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "max_tokens": self._max_tokens,
                "temperature": 0.1,
            },
            ollama=False,
        )


class FakeLLMClient:
    def __init__(self, answer: str = "fake answer") -> None:
        self.answer = answer
        self.calls: list[tuple[str, str]] = []

    def generate(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.answer


def build_llm_client(settings: Settings) -> LLMClient:
    if settings.llm_provider == "ollama":
        if not settings.ollama_model.strip():
            raise LLMConfigError("Ollama model is required.")
        return OllamaLLMClient(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            timeout=settings.llm_timeout_seconds,
            retries=settings.llm_max_retries,
            max_retry_wait=settings.llm_max_retry_wait_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
        )
    if settings.llm_provider == "hosted":
        key = (
            settings.hosted_llm_api_key.get_secret_value()
            if settings.hosted_llm_api_key
            else ""
        )
        if not key.strip() or not settings.hosted_llm_model.strip():
            raise LLMConfigError("Hosted provider model and API key are required.")
        return HostedLLMClient(
            base_url=settings.hosted_llm_base_url,
            model=settings.hosted_llm_model,
            timeout=settings.llm_timeout_seconds,
            retries=settings.llm_max_retries,
            max_retry_wait=settings.llm_max_retry_wait_seconds,
            max_output_tokens=settings.llm_max_output_tokens,
            api_key=key,
        )
    raise LLMConfigError("Unsupported language model provider.")
