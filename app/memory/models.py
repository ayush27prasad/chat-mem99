import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, field_validator

Importance = Literal[1, 2, 3, 4, 5]


class MemoryCategory(StrEnum):
    GOAL = "goal"
    PREFERENCE = "preference"
    INTEREST = "interest"
    PERSONAL_FACT = "personal_fact"


class MemoryCandidate(BaseModel):
    key: str
    category: MemoryCategory
    content: str
    keywords: list[str]
    importance: Importance
    expires_on: date | None

    @field_validator("key")
    @classmethod
    def _to_snake_case(cls, value: str) -> str:
        key = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
        if not key:
            raise ValueError("key must contain letters or digits")
        return key


class ExtractionResult(BaseModel):
    memories: list[MemoryCandidate]


@dataclass(frozen=True, slots=True)
class Memory:
    id: int
    key: str
    category: MemoryCategory
    content: str
