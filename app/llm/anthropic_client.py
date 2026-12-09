from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import anthropic
from anthropic import AsyncAnthropic
from anthropic.types import MessageParam
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.llm.base import LLMError, Message


class AnthropicLLM:
    def __init__(self, client: AsyncAnthropic, *, model: str, effort: str, max_tokens: int) -> None:
        self._client = client
        self._model = model
        self._effort = effort
        self._max_tokens = max_tokens

    @classmethod
    def from_settings(cls, settings: Settings) -> "AnthropicLLM":
        api_key = settings.anthropic_api_key
        client = AsyncAnthropic(
            api_key=(api_key.get_secret_value().strip() if api_key else "") or None,
            timeout=settings.llm_timeout_seconds,
        )
        return cls(
            client,
            model=settings.llm_model,
            effort=settings.llm_effort,
            max_tokens=settings.llm_max_tokens,
        )

    async def generate(self, *, system: str, messages: Sequence[Message]) -> str:
        self._require_api_key()
        with _provider_errors():
            response = await self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=_to_params(messages),
                output_config={"effort": self._effort},
            )
        _raise_if_refused(response.stop_reason)
        text = "".join(block.text for block in response.content if block.type == "text").strip()
        if not text:
            raise LLMError("model returned no text")
        return text

    async def generate_structured[T: BaseModel](
        self, *, system: str, messages: Sequence[Message], schema: type[T]
    ) -> T:
        self._require_api_key()
        with _provider_errors():
            response = await self._client.messages.parse(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=_to_params(messages),
                output_config={"effort": self._effort},
                output_format=schema,
            )
        _raise_if_refused(response.stop_reason)
        if response.parsed_output is None:
            raise LLMError("model returned no structured output")
        return response.parsed_output

    def _require_api_key(self) -> None:
        if not self._client.api_key:
            raise LLMError("ANTHROPIC_API_KEY is not set")


def _to_params(messages: Sequence[Message]) -> list[MessageParam]:
    return [{"role": message.role, "content": message.content} for message in messages]


def _raise_if_refused(stop_reason: str | None) -> None:
    if stop_reason == "refusal":
        raise LLMError("model declined the request")


@contextmanager
def _provider_errors() -> Iterator[None]:
    try:
        yield
    except anthropic.APIConnectionError as exc:
        cause = type(exc.__cause__ or exc).__name__
        raise LLMError(f"could not reach the Anthropic API ({cause})") from exc
    except anthropic.RateLimitError as exc:
        raise LLMError("rate limited by the Anthropic API") from exc
    except anthropic.APIStatusError as exc:
        raise LLMError(f"Anthropic API returned HTTP {exc.status_code}") from exc
    except ValidationError as exc:
        raise LLMError("model output did not match the expected schema") from exc
    except anthropic.AnthropicError as exc:
        raise LLMError(f"Anthropic SDK error: {exc}") from exc
