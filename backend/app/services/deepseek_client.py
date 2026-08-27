"""Unified async DeepSeek client with retry, timeout, token stats, and sanitized errors."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from openai import AsyncOpenAI, APIConnectionError, APITimeoutError, RateLimitError
from pydantic import BaseModel, ValidationError

from ..core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class ChatResult:
    content: str
    token_usage: TokenUsage
    duration_ms: float


class DeepSeekClient:
    """Async wrapper around OpenAI-compatible DeepSeek API.

    - JSON output mode
    - Pydantic validation of structured responses
    - One retry on JSON parse failure (with error context)
    - One retry on network failure (short delay)
    - Token counting
    - Sanitized error messages (no API key leakage)
    """

    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None):
        self._api_key = api_key or settings.DEEPSEEK_API_KEY
        self._base_url = base_url or settings.DEEPSEEK_BASE_URL
        self._model = model or settings.DEEPSEEK_MODEL
        self._client: AsyncOpenAI | None = None
        self._total_tokens = TokenUsage()

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            self._client = AsyncOpenAI(
                api_key=self._api_key,
                base_url=self._base_url,
                timeout=120.0,
            )
        return self._client

    @property
    def total_tokens(self) -> TokenUsage:
        return self._total_tokens

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        timeout: float = 120.0,
    ) -> ChatResult:
        """Send chat completion request with one retry on failure."""
        client = self._get_client()
        last_error: Exception | None = None

        for attempt in range(2):
            start = time.monotonic()
            try:
                response = await asyncio.wait_for(
                    client.chat.completions.create(
                        model=self._model,
                        messages=messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                        response_format={"type": "json_object"},
                    ),
                    timeout=timeout,
                )
                duration_ms = (time.monotonic() - start) * 1000
                content = response.choices[0].message.content or ""
                logger.debug("DeepSeek response content length: %d", len(content))
                usage = TokenUsage(
                    prompt_tokens=response.usage.prompt_tokens if response.usage else 0,
                    completion_tokens=response.usage.completion_tokens if response.usage else 0,
                    total_tokens=response.usage.total_tokens if response.usage else 0,
                )
                self._total_tokens.prompt_tokens += usage.prompt_tokens
                self._total_tokens.completion_tokens += usage.completion_tokens
                self._total_tokens.total_tokens += usage.total_tokens
                return ChatResult(content=content, token_usage=usage, duration_ms=duration_ms)

            except (APIConnectionError, APITimeoutError, RateLimitError) as e:
                last_error = e
                if attempt == 0:
                    logger.warning("DeepSeek network error (attempt %d): %s", attempt + 1, _sanitize_error(e))
                    await asyncio.sleep(2.0)
                    continue
                break
            except Exception as e:
                last_error = e
                break

        raise DeepSeekError(f"DeepSeek request failed: {_sanitize_error(last_error)}")

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        response_model: type[BaseModel],
        *,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        timeout: float = 120.0,
    ) -> tuple[BaseModel, TokenUsage, float]:
        """Chat with JSON output and Pydantic validation. Retries once on parse failure."""
        for attempt in range(2):
            result = await self.chat(
                messages, temperature=temperature, max_tokens=max_tokens, timeout=timeout
            )
            logger.debug("chat_json attempt %d: content length=%d, tokens=%d",
                         attempt + 1, len(result.content), result.token_usage.total_tokens)
            try:
                data = json.loads(result.content)
                validated = response_model.model_validate(data)
                return validated, result.token_usage, result.duration_ms
            except (json.JSONDecodeError, ValidationError) as e:
                if attempt == 0:
                    # Retry with error context
                    error_msg = f"Previous response failed validation: {e}. Please return valid JSON matching the required schema."
                    messages = messages + [
                        {"role": "assistant", "content": result.content},
                        {"role": "user", "content": error_msg},
                    ]
                    logger.warning("JSON parse/validation failed (attempt %d): %s", attempt + 1, str(e)[:200])
                    continue
                raise DeepSeekError(f"JSON validation failed after retry: {_sanitize_error(e)}")

        raise DeepSeekError("Unexpected chat_json failure")


class DeepSeekError(Exception):
    """Raised when DeepSeek API call fails after retries."""


def _sanitize_error(e: Exception | None) -> str:
    """Remove API keys and sensitive info from error messages."""
    if e is None:
        return "unknown error"
    msg = str(e)
    # Remove any API key patterns
    import re
    msg = re.sub(r'sk-[a-zA-Z0-9]{20,}', 'sk-***REDACTED***', msg)
    msg = re.sub(r'api[_-]?key[=:]\s*["\']?[^\s"\']{10,}["\']?', 'api_key=***REDACTED***', msg, flags=re.IGNORECASE)
    return msg[:500]
