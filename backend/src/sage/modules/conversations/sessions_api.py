"""Personal chat-session HTTP API."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query

from sage.modules.auth import get_current_user
from sage.modules.conversations.message_store import message_store

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _session_id(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "session_id 必须是 UUID") from exc


@router.get("")
async def list_sessions(current_user: dict = Depends(get_current_user)) -> dict[str, object]:
    return {"sessions": await message_store.list_sessions(user_id=str(current_user["id"]))}


@router.get("/{session_id}/messages")
async def get_messages(
    session_id: str,
    limit: int = Query(100, ge=1, le=500),
    current_user: dict = Depends(get_current_user),
) -> dict[str, object]:
    normalized = _session_id(session_id)
    messages = await message_store.load_recent(
        user_id=str(current_user["id"]),
        session_id=normalized,
        limit=limit,
    )
    return {"session_id": normalized, "messages": messages}


@router.delete("/{session_id}")
async def delete_session(
    session_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict[str, int]:
    deleted = await message_store.delete_session(
        user_id=str(current_user["id"]),
        session_id=_session_id(session_id),
    )
    if deleted == 0:
        raise HTTPException(404, "会话不存在")
    return {"deleted": deleted}
