from collections.abc import Sequence
from datetime import date

from app.llm.base import LLMClient, Message
from app.memory.models import ExtractionResult, Memory, MemoryCandidate
from app.prompts import EXTRACTION_SYSTEM_PROMPT, build_extraction_input

_CONTEXT_MESSAGES = 4


class MemoryExtractor:
    """Asks the LLM which facts in a user message are worth keeping long term."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def extract(
        self,
        message: str,
        *,
        history: Sequence[Message],
        stored: Sequence[Memory],
        today: date,
    ) -> list[MemoryCandidate]:
        prompt = build_extraction_input(
            message, context=history[-_CONTEXT_MESSAGES:], stored=stored, today=today
        )
        result = await self._llm.generate_structured(
            system=EXTRACTION_SYSTEM_PROMPT,
            messages=[Message("user", prompt)],
            schema=ExtractionResult,
        )
        return result.memories
