from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.llm.base import LLMError, Message
from app.memory.models import MemoryCandidate
from app.prompts import SUMMARY_SYSTEM_PROMPT


@dataclass(frozen=True)
class GenerateCall:
    system: str
    messages: list[Message]


class FakeLLM:
    def __init__(self) -> None:
        self.reply = "fake reply"
        self.summary = "fake summary"
        self.generate_error: LLMError | None = None
        self.extraction_error: LLMError | None = None
        self.summary_error: LLMError | None = None
        self.generate_calls: list[GenerateCall] = []
        self.extraction_prompts: list[str] = []
        self.summary_prompts: list[str] = []
        self._extractions: deque[list[MemoryCandidate]] = deque()

    def queue_extraction(self, *candidates: MemoryCandidate) -> None:
        self._extractions.append(list(candidates))

    @property
    def last_call(self) -> GenerateCall:
        return self.generate_calls[-1]

    async def generate(self, *, system: str, messages: Sequence[Message]) -> str:
        if system == SUMMARY_SYSTEM_PROMPT:
            return self._summarise(messages[-1].content)
        if self.generate_error:
            raise self.generate_error
        self.generate_calls.append(GenerateCall(system, list(messages)))
        return self.reply

    async def generate_structured[T: BaseModel](
        self, *, system: str, messages: Sequence[Message], schema: type[T]
    ) -> T:
        if self.extraction_error:
            raise self.extraction_error
        self.extraction_prompts.append(messages[-1].content)
        memories = self._extractions.popleft() if self._extractions else []
        return schema.model_validate({"memories": memories})

    def _summarise(self, prompt: str) -> str:
        if self.summary_error:
            raise self.summary_error
        self.summary_prompts.append(prompt)
        return self.summary
