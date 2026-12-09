from typing import Annotated

from pydantic import BaseModel, StringConstraints

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
]


class ChatRequest(BaseModel):
    user_id: Identifier
    session_id: Identifier
    message: MessageText


class ChatResponse(BaseModel):
    user_id: str
    session_id: str
    response: str
    context_used: list[str]
    memories_saved: list[str]
    memories_updated: list[str]
    fallback: bool
