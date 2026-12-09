from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.llm.base import LLMError, Message
from app.memory.models import MemoryCandidate


@dataclass(frozen=True)
class GenerateCall:
    system: str
    messages: list[Message]


class FakeLLM:
    def __init__(self) -> None:
        self.reply = "fake reply"
        self.error: LLMError | None = None
        self.generate_calls: list[GenerateCall] = []
        self._extractions: deque[list[MemoryCandidate]] = deque()

    def queue_extraction(self, *candidates: MemoryCandidate) -> None:
        self._extractions.append(list(candidates))

    @property
    def last_call(self) -> GenerateCall:
        return self.generate_calls[-1]

    async def generate(self, *, system: str, messages: Sequence[Message]) -> str:
        if self.error:
            raise self.error
        self.generate_calls.append(GenerateCall(system, list(messages)))
        return self.reply

    async def generate_structured[T: BaseModel](
        self, *, system: str, messages: Sequence[Message], schema: type[T]
    ) -> T:
        if self.error:
            raise self.error
        memories = self._extractions.popleft() if self._extractions else []
        return schema.model_validate({"memories": memories})
