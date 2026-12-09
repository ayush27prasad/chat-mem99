import asyncio
import logging
from dataclasses import dataclass
from datetime import date

from app.conversation import ConversationStore
from app.llm.base import LLMClient, Message
from app.memory.extractor import MemoryExtractor
from app.memory.retriever import MemoryRetriever
from app.memory.store import MemoryStore
from app.prompts import build_chat_system

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ChatResult:
    response: str
    context_used: list[str]
    memories_saved: list[str]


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
        history = await self._conversations.recent(user_id, session_id, turns=self._history_turns)
        context = await self._retriever.retrieve(user_id, message, history)

        reply, candidates = await asyncio.gather(
            self._llm.generate(
                system=build_chat_system(context, today=date.today()),
                messages=[*history, Message("user", message)],
            ),
            self._extractor.extract(message, history),
        )

        await self._memories.save(user_id, session_id, candidates)
        await self._conversations.append_turn(
            user_id, session_id, user_message=message, assistant_message=reply
        )

        saved = [candidate.key for candidate in candidates]
        if saved:
            logger.info("saved memories for user %s: %s", user_id, saved)
        return ChatResult(
            response=reply,
            context_used=[memory.key for memory in context],
            memories_saved=saved,
        )
