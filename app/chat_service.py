import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.conversation import ConversationStore
from app.llm.base import LLMClient, LLMError, Message
from app.memory.extractor import MemoryExtractor
from app.memory.models import Memory, MemoryCandidate
from app.memory.retriever import MemoryRetriever
from app.memory.store import MemoryStore
from app.prompts import build_chat_system, build_fallback_reply

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ChatResult:
    response: str
    context_used: list[str]
    memories_saved: list[str]
    memories_updated: list[str]
    fallback: bool


class ChatService:
    def __init__(
        self,
        *,
        llm: LLMClient,
        conversations: ConversationStore,
        memories: MemoryStore,
        retriever: MemoryRetriever,
        extractor: MemoryExtractor,
        history_turns: int,
    ) -> None:
        self._llm = llm
        self._conversations = conversations
        self._memories = memories
        self._retriever = retriever
        self._extractor = extractor
        self._history_turns = history_turns

    async def respond(self, user_id: str, session_id: str, message: str) -> ChatResult:
        today = date.today()
        await self._memories.delete_expired(user_id, today)
        history = await self._conversations.recent(user_id, session_id, turns=self._history_turns)
        context = await self._retriever.retrieve(user_id, message, history)

        reply, candidates = await asyncio.gather(
            self._generate_reply(message, history, context, today),
            self._extract_memories(message, history, context, today),
        )

        outcome = await self._memories.save(user_id, session_id, candidates)
        if reply is not None:
            await self._conversations.append_turn(
                user_id, session_id, user_message=message, assistant_message=reply
            )

        return ChatResult(
            response=reply if reply is not None else build_fallback_reply(context),
            context_used=[memory.key for memory in context],
            memories_saved=outcome.created,
            memories_updated=outcome.updated,
            fallback=reply is None,
        )

    async def _generate_reply(
        self, message: str, history: Sequence[Message], context: Sequence[Memory], today: date
    ) -> str | None:
        try:
            return await self._llm.generate(
                system=build_chat_system(context, today=today),
                messages=[*history, Message("user", message)],
            )
        except LLMError as exc:
            logger.warning("reply generation failed, sending the fallback reply: %s", exc)
            return None

    async def _extract_memories(
        self, message: str, history: Sequence[Message], context: Sequence[Memory], today: date
    ) -> list[MemoryCandidate]:
        try:
            return await self._extractor.extract(
                message, history=history, stored=context, today=today
            )
        except LLMError as exc:
            logger.warning("memory extraction failed, nothing saved for this message: %s", exc)
            return []
