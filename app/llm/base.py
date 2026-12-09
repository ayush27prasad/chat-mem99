from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel


@dataclass(frozen=True, slots=True)
class Message:
    role: Literal["user", "assistant"]
    content: str


class LLMError(Exception):
    """The provider could not produce a usable completion."""


class LLMClient(Protocol):
    async def generate(self, *, system: str, messages: Sequence[Message]) -> str: ...

    async def generate_structured[T: BaseModel](
        self, *, system: str, messages: Sequence[Message], schema: type[T]
    ) -> T: ...
