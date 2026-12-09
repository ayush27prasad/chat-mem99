from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.chat_service import ChatService
from app.config import Settings
from app.conversation import ConversationStore
from app.database import connect
from app.memory.extractor import MemoryExtractor
from app.memory.retriever import MemoryRetriever
from app.memory.store import MemoryStore
from app.schemas import ChatRequest, ChatResponse
from app.summariser import ConversationSummariser

router = APIRouter()


async def get_chat_service(request: Request) -> AsyncIterator[ChatService]:
    settings: Settings = request.app.state.settings
    llm = request.app.state.llm
    async with connect(settings.database_path) as db:
        memories = MemoryStore(db)
        yield ChatService(
            llm=llm,
            conversations=ConversationStore(db),
            memories=memories,
            retriever=MemoryRetriever(memories, top_k=settings.memory_top_k),
            extractor=MemoryExtractor(llm),
            summariser=ConversationSummariser(llm),
            history_turns=settings.history_turns,
            summary_batch_turns=settings.summary_batch_turns,
        )


@router.post("/chat")
async def chat(
    payload: ChatRequest, service: Annotated[ChatService, Depends(get_chat_service)]
) -> ChatResponse:
    result = await service.respond(payload.user_id, payload.session_id, payload.message)
    return ChatResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=result.response,
        context_used=result.context_used,
        memories_saved=result.memories_saved,
        memories_updated=result.memories_updated,
        fallback=result.fallback,
    )
