from collections.abc import Sequence
from datetime import date

from app.llm.base import LLMClient, Message
from app.memory.models import ExtractionResult, MemoryCandidate
from app.prompts import EXTRACTION_SYSTEM_PROMPT, build_extraction_input

_CONTEXT_MESSAGES = 4


class MemoryExtractor:
    """Asks the LLM which facts in a user message are worth keeping long term."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    async def extract(self, message: str, history: Sequence[Message]) -> list[MemoryCandidate]:
        prompt = build_extraction_input(message, history[-_CONTEXT_MESSAGES:], today=date.today())
        result = await self._llm.generate_structured(
            system=EXTRACTION_SYSTEM_PROMPT,
            messages=[Message("user", prompt)],
            schema=ExtractionResult,
        )
        return result.memories
