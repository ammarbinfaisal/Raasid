"""LLM router — calls Anthropic, OpenAI, or OpenRouter APIs.

Routes requests to the cheapest/fastest model that can handle the task.
Clients are initialised lazily (only when that provider is first used).
"""

from __future__ import annotations

import time
from typing import Any

import anthropic
import openai

from osint_harness.config import settings
from osint_harness.models.schemas import LLMProvider, LLMRequest, LLMResponse

# ---------------------------------------------------------------------------
# Cost table: (input $/1M tokens, output $/1M tokens)
# ---------------------------------------------------------------------------

COST_PER_1M: dict[str, tuple[float, float]] = {
    "claude-haiku": (0.80, 4.00),
    "claude-sonnet": (3.00, 15.00),
    "claude-opus": (15.00, 75.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
}


def _estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Return a rough cost estimate in USD."""
    for prefix, (in_rate, out_rate) in COST_PER_1M.items():
        if model.startswith(prefix):
            return (input_tokens * in_rate + output_tokens * out_rate) / 1_000_000
    return 0.0


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class LLMError(Exception):
    def __init__(self, message: str, provider: str = "") -> None:
        super().__init__(message)
        self.provider = provider


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------


class LLMRouter:
    """Routes LLM requests to Anthropic, OpenAI, or OpenRouter."""

    def __init__(self) -> None:
        self._anthropic: anthropic.AsyncAnthropic | None = None
        self._openai: openai.AsyncOpenAI | None = None
        self._openrouter: openai.AsyncOpenAI | None = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def close(self) -> None:
        """Close all active provider clients."""
        if self._anthropic is not None:
            await self._anthropic.close()
        if self._openai is not None:
            await self._openai.close()
        if self._openrouter is not None:
            await self._openrouter.close()

    async def __aenter__(self) -> LLMRouter:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    # ------------------------------------------------------------------
    # Lazy client initialisation
    # ------------------------------------------------------------------

    def _get_anthropic(self) -> anthropic.AsyncAnthropic:
        if self._anthropic is None:
            self._anthropic = anthropic.AsyncAnthropic(
                api_key=settings.anthropic_api_key
            )
        return self._anthropic

    def _get_openai(self) -> openai.AsyncOpenAI:
        if self._openai is None:
            self._openai = openai.AsyncOpenAI(api_key=settings.openai_api_key)
        return self._openai

    def _get_openrouter(self) -> openai.AsyncOpenAI:
        if self._openrouter is None:
            self._openrouter = openai.AsyncOpenAI(
                api_key=settings.openrouter_api_key,
                base_url=settings.openrouter_base_url,
            )
        return self._openrouter

    # ------------------------------------------------------------------
    # Low-level: send any LLMRequest
    # ------------------------------------------------------------------

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send *request* to the appropriate provider and return an LLMResponse."""
        t0 = time.monotonic()

        try:
            if request.provider == LLMProvider.ANTHROPIC:
                return await self._complete_anthropic(request, t0)
            elif request.provider == LLMProvider.OPENAI:
                return await self._complete_openai(
                    request, self._get_openai(), t0
                )
            elif request.provider == LLMProvider.OPENROUTER:
                return await self._complete_openai(
                    request, self._get_openrouter(), t0
                )
            else:
                raise LLMError(
                    f"Unknown provider: {request.provider}",
                    provider=str(request.provider),
                )
        except LLMError:
            raise
        except anthropic.APIError as exc:
            raise LLMError(str(exc), provider=LLMProvider.ANTHROPIC) from exc
        except openai.APIError as exc:
            raise LLMError(str(exc), provider=str(request.provider)) from exc
        except Exception as exc:
            raise LLMError(str(exc), provider=str(request.provider)) from exc

    async def _complete_anthropic(
        self, request: LLMRequest, t0: float
    ) -> LLMResponse:
        """Send request via the Anthropic messages API."""
        client = self._get_anthropic()

        kwargs: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "messages": request.messages,
        }
        if request.system:
            kwargs["system"] = request.system

        response = await client.messages.create(**kwargs)

        content = "".join(
            block.text
            for block in response.content
            if block.type == "text"
        )
        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens
        duration_ms = int((time.monotonic() - t0) * 1000)

        return LLMResponse(
            content=content,
            model=response.model,
            provider=LLMProvider.ANTHROPIC,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=_estimate_cost(request.model, input_tokens, output_tokens),
            duration_ms=duration_ms,
        )

    async def _complete_openai(
        self,
        request: LLMRequest,
        client: openai.AsyncOpenAI,
        t0: float,
    ) -> LLMResponse:
        """Send request via an OpenAI-compatible API (OpenAI or OpenRouter)."""
        messages: list[dict[str, Any]] = []

        if request.system:
            messages.append({"role": "system", "content": request.system})
        messages.extend(request.messages)

        response = await client.chat.completions.create(
            model=request.model,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=request.max_tokens,
            temperature=request.temperature,
        )

        content = response.choices[0].message.content or ""
        input_tokens = response.usage.prompt_tokens if response.usage else 0
        output_tokens = response.usage.completion_tokens if response.usage else 0
        duration_ms = int((time.monotonic() - t0) * 1000)

        return LLMResponse(
            content=content,
            model=response.model,
            provider=request.provider,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=_estimate_cost(request.model, input_tokens, output_tokens),
            duration_ms=duration_ms,
        )

    # ------------------------------------------------------------------
    # High-level convenience methods
    # ------------------------------------------------------------------

    async def fast(
        self,
        prompt: str,
        *,
        system: str | None = None,
    ) -> LLMResponse:
        """Cheapest/fastest model — for extraction, classification, simple tasks."""
        provider_str = settings.default_llm_provider.lower()
        provider = LLMProvider(provider_str) if provider_str in LLMProvider._value2member_map_ else LLMProvider.ANTHROPIC  # noqa: SLF001
        return await self.complete(
            LLMRequest(
                provider=provider,
                model=settings.default_fast_model,
                messages=[{"role": "user", "content": prompt}],
                system=system,
            )
        )

    async def strong(
        self,
        prompt: str,
        *,
        system: str | None = None,
    ) -> LLMResponse:
        """Most capable model — for reasoning, analysis, complex tasks."""
        provider_str = settings.default_llm_provider.lower()
        provider = LLMProvider(provider_str) if provider_str in LLMProvider._value2member_map_ else LLMProvider.ANTHROPIC  # noqa: SLF001
        return await self.complete(
            LLMRequest(
                provider=provider,
                model=settings.default_strong_model,
                messages=[{"role": "user", "content": prompt}],
                system=system,
            )
        )

    async def analyze_image(
        self,
        image_base64: str,
        prompt: str,
        *,
        mime_type: str = "image/png",
    ) -> LLMResponse:
        """Use a vision model to analyse an image supplied as base64."""
        provider_str = settings.default_llm_provider.lower()
        provider = LLMProvider(provider_str) if provider_str in LLMProvider._value2member_map_ else LLMProvider.ANTHROPIC  # noqa: SLF001

        if provider == LLMProvider.ANTHROPIC:
            messages: list[dict[str, Any]] = [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": mime_type,
                                "data": image_base64,
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ]
        else:
            # OpenAI / OpenRouter format
            messages = [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime_type};base64,{image_base64}"
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ]

        return await self.complete(
            LLMRequest(
                provider=provider,
                model=settings.default_vision_model,
                messages=messages,
            )
        )

    async def extract_structured(
        self,
        text: str,
        schema_description: str,
    ) -> LLMResponse:
        """Use the fast model to extract structured data from text."""
        system = (
            "You are a precise data extraction assistant. "
            "Return only valid JSON that matches the requested schema. "
            "Do not include any explanation or markdown — just the JSON object."
        )
        prompt = (
            f"Extract structured data from the following text.\n\n"
            f"Schema description:\n{schema_description}\n\n"
            f"Text to extract from:\n{text}"
        )
        return await self.fast(prompt, system=system)
