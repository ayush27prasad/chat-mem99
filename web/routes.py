from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.database import connect
from web.user_data import SavedMemory, SessionSummary, UserDataStore

INDEX_PAGE = FilePath(__file__).parent / "static" / "index.html"

router = APIRouter()

UserId = Annotated[str, Path(min_length=1, max_length=128)]
SessionId = Annotated[str, Path(min_length=1, max_length=128)]


class MemoryList(BaseModel):
    user_id: str
    memories: list[SavedMemory]


async def get_user_data(request: Request) -> AsyncIterator[UserDataStore]:
    async with connect(request.app.state.settings.database_path) as db:
        yield UserDataStore(db)


UserData = Annotated[UserDataStore, Depends(get_user_data)]


@router.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(INDEX_PAGE)


@router.get("/health", include_in_schema=False)
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/access", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
async def access() -> None:
    return None


@router.get("/users/{user_id}/memories")
async def list_memories(user_id: UserId, user_data: UserData) -> MemoryList:
    memories = await user_data.memories(user_id, today=date.today())
    return MemoryList(user_id=user_id, memories=memories)


@router.get("/users/{user_id}/sessions/{session_id}/summary")
async def session_summary(
    user_id: UserId, session_id: SessionId, user_data: UserData
) -> SessionSummary:
    return await user_data.summary(user_id, session_id)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user_data(user_id: UserId, user_data: UserData) -> None:
    await user_data.delete(user_id)
