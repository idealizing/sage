"""HTTP transport for streaming chat."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sage.modules.auth.dependencies import get_current_user
from sage.modules.conversations.chat_service import chat_service
from sage.modules.conversations.schemas import ChatRequest

router = APIRouter()


def _event(payload: dict[str, Any]) -> bytes:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()


@router.post("/completions/stream")
async def stream_chat(
    body: ChatRequest,
    http_request: Request,
    current_user: dict = Depends(get_current_user),
) -> StreamingResponse:
    try:
        session_id = str(uuid.UUID(body.session_id))
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "session_id 必须是 UUID") from exc
    http_request.state.principal_source = "chat"

    async def generate() -> AsyncIterator[bytes]:
        async for stream_event in chat_service.stream(
            user_id=str(current_user["id"]),
            session_id=session_id,
            message=body.message,
            images=body.images,
            is_disconnected=http_request.is_disconnected,
        ):
            if stream_event["type"] == "done":
                yield b"data: [DONE]\n\n"
            else:
                yield _event(stream_event)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
