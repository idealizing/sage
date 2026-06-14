"""Session CRUD — now reads/writes chat_messages only.

The legacy LangGraph checkpointer path is removed. All session history is
sourced from the unified chat_messages table.

API surface (workspaces scoped, user-scoped):
- GET    /sessions?workspace_id=X                       list sessions
- GET    /sessions/{session_id}/messages?workspace_id=X  list messages
- DELETE /sessions/{session_id}?workspace_id=X            delete session
"""
import uuid as _uuid

from fastapi import APIRouter, Depends, HTTPException, Query

from sage.modules.auth import get_current_user
from sage.modules.conversations.message_store import message_store

router = APIRouter()


def _validate_session_id(raw: str) -> str:
    """session_id must be a UUID (post-v2 model)."""
    try:
        return str(_uuid.UUID(raw))
    except (ValueError, TypeError):
        raise HTTPException(400, "session_id must be a UUID")


@router.get("/sessions")
async def list_sessions(
    workspace_id: str = Query(..., description="工作空间 UUID"),
    current_user: dict = Depends(get_current_user),
):
    """List current user's sessions in the given workspace, newest first."""
    sessions = await message_store.list_sessions(
        user_id=current_user["id"], workspace_id=workspace_id
    )
    return {"sessions": sessions}


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(
    session_id: str,
    workspace_id: str = Query(..., description="工作空间 UUID"),
    limit: int = Query(100, ge=1, le=500),
    current_user: dict = Depends(get_current_user),
):
    """Get recent messages for a session."""
    sid = _validate_session_id(session_id)
    messages = await message_store.load_recent(
        user_id=current_user["id"],
        workspace_id=workspace_id,
        session_id=sid,
        limit=limit,
    )
    return {"session_id": sid, "messages": messages}


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    workspace_id: str = Query(..., description="工作空间 UUID"),
    current_user: dict = Depends(get_current_user),
):
    """Delete all messages of a session."""
    sid = _validate_session_id(session_id)
    n = await message_store.delete_session(
        user_id=current_user["id"],
        workspace_id=workspace_id,
        session_id=sid,
    )
    if n == 0:
        raise HTTPException(404, "会话不存在")
    return {"deleted": n}