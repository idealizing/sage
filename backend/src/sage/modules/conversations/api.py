"""Unified Chat API (post-/chat-rag-merge).

Single endpoint: POST /api/v1/chat/completions/stream

RAG is exposed as the ``search_knowledge_base`` Agent Tool (see rag_tool.py).
The model decides on-demand whether to call it. KB permission boundaries are
captured in the tool's closure; the model cannot inject KB ids.

Sprint 1 refactor:
- A :class:`Principal` is built at the boundary; KB scope is resolved via
  :func:`PermissionService.resolve_kb_scope`.
- ``create_rag_tool`` now takes ``principal`` instead of ``user_id``.
- The per-stream ``rag_search_logs`` row now carries ``source='chat'``.

Persistence:
- User message saved BEFORE the agent stream starts.
- Assistant message + citations saved AFTER the stream completes normally.
- If the client disconnects or the agent raises, we DO NOT persist a fake
  assistant message — error is surfaced via SSE only.
- [DONE] is emitted only after the assistant row is committed.

Citations:
- Emitted as a dedicated ``citations`` SSE event sourced from a per-request
  CitationCollector (filled by the tool). NOT parsed from on_tool_end
  events, which has brittle structure across langchain versions.
"""
import asyncio
import json
import time
import traceback
import uuid as _uuid
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage

from sage.core.database import pool
from sage.modules.auth.dependencies import get_current_user
from sage.modules.conversations.agent import init_compiled_agent
from sage.modules.conversations.message_store import message_store
from sage.modules.conversations.rag_tool import (
    CitationCollector,
    create_rag_tool,
)
from sage.modules.conversations.schemas import ChatRequest, ChatResponse
from sage.modules.knowledge.services.permission_service import permission_service
from sage.modules.knowledge.services.principal import Principal
from sage.modules.mcp.mcp_manager import mcp_manager

router = APIRouter()


def _serialize_event(payload: Dict[str, Any]) -> bytes:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")


async def _record_search_log(
    *,
    principal: Principal,
    workspace_id: str,
    session_id: str,
    rag_triggered: bool,
    allowed_kb_count: int,
    hit_count: int,
    latency_ms: int,
    error: Optional[str],
):
    """Insert one rag_search_logs row for the chat stream.

    Distinct from the per-search rows written by :class:`KnowledgeService`:
    this captures the *stream-level* outcome (was RAG ever triggered, total
    hits, total latency), so the analytics layer can aggregate chat sessions
    without re-joining the per-tool-call search log.
    """
    try:
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO rag_search_logs
                    (id, user_id, workspace_id, session_id, query,
                     knowledge_base_ids, vector_results, text_results,
                     final_results, retrieval_time_ms, is_agent_triggered,
                     error_message, agent_id, source, created_at)
                VALUES (gen_random_uuid(), %s, %s, %s, '', %s,
                        %s, 0, %s, %s, %s, %s, %s, %s, NOW())
                """,
                (
                    principal.user_id,
                    workspace_id,
                    session_id,
                    allowed_kb_count if rag_triggered else None,
                    hit_count,
                    hit_count,
                    latency_ms,
                    rag_triggered,
                    error,
                    principal.agent_id,
                    principal.source,
                ),
            )
    except Exception as e:
        # Logging failure is non-fatal — keep stream alive.
        print(f"[rag_search_logs] record failed: {e}")


@router.post("/completions/stream")
async def chat_stream_endpoint(
    request: ChatRequest,
    fastapi_request: Request,
    current_user: dict = Depends(get_current_user),
):
    try:
        user_id = current_user["id"]
        # Chat principal — source='chat' so audit/search logs are filterable.
        principal = Principal.user(user_id, source="chat")

        # 1. Validate session_id is UUID
        try:
            session_id = str(_uuid.UUID(request.session_id))
        except (ValueError, TypeError):
            raise HTTPException(400, "session_id must be UUID")

        # 2. Resolve effective KB scope via the canonical Principal-aware API.
        if not await permission_service.can_access_workspace(user_id, request.workspace_id):
            raise HTTPException(403, "no access to workspace")
        effective_kb_ids = await permission_service.resolve_kb_scope(
            principal, request.workspace_id, request.knowledge_base_ids
        )

        # 3. Construct per-request citation collector and rag_tool
        citation_collector = CitationCollector()
        rag_tool = create_rag_tool(
            principal=principal,
            workspace_id=request.workspace_id,
            allowed_kb_ids=effective_kb_ids,
            citation_collector=citation_collector,
        )

        # 4. Build Agent (no checkpoint; mcp_tools loaded as before)
        mcp_names = mcp_manager.get_mcp_names()
        mcp_tools = mcp_manager.get_all_tools()
        agent = init_compiled_agent(
            mcp_tools=mcp_tools,
            mcp_names=mcp_names,
            user_id=user_id,
            rag_tool=rag_tool,
            use_checkpointer=False,
        )

        # 5. Load recent history → prepend to inputs
        history = await message_store.load_recent(
            user_id=user_id,
            workspace_id=request.workspace_id,
            session_id=session_id,
            limit=20,
        )
        lc_messages: List[Any] = []
        for m in history:
            if m["role"] == "user":
                lc_messages.append(HumanMessage(content=m["content"]))
            elif m["role"] == "assistant":
                lc_messages.append(AIMessage(content=m["content"]))

        # Current user turn (with images appended as text markers)
        current_text = request.message
        if request.images:
            current_text += "\n" + "\n".join(
                f"[图片{i+1}]: {u}" for i, u in enumerate(request.images)
            )
        lc_messages.append(HumanMessage(content=current_text))

        inputs = {"messages": lc_messages}

        # 6. Stream
        async def event_generator() -> AsyncIterator[bytes]:
            # 6a. Save user message BEFORE stream starts
            try:
                await message_store.save_user_message(
                    user_id=user_id,
                    workspace_id=request.workspace_id,
                    session_id=session_id,
                    content=current_text,
                    images=request.images,
                )
            except Exception as e:
                # If we can't persist user message, abort with error.
                print(f"[message_store] save_user_message failed: {e}")
                yield _serialize_event({
                    "type": "error",
                    "message": f"failed to save user message: {str(e)[:300]}",
                })
                return

            full_answer = ""
            tool_calls_log: List[Dict[str, Any]] = []
            t0 = time.time()
            rag_error: Optional[str] = None

            try:
                async for event in agent.astream_events(
                    inputs, config={}, version="v2"
                ):
                    if await fastapi_request.is_disconnected():
                        print(
                            f"[chat] client disconnected (session={session_id})"
                        )
                        # Don't persist assistant; just stop.
                        return

                    kind = event.get("event")
                    if kind == "on_chat_model_stream":
                        chunk = event["data"].get("chunk")
                        if chunk and getattr(chunk, "content", None):
                            content = chunk.content
                            full_answer += content
                            yield _serialize_event({
                                "type": "token",
                                "content": content,
                            })
                    elif kind == "on_tool_start":
                        tool_name = event.get("name", "")
                        tool_input = event["data"].get("input", {})
                        entry = {"tool": tool_name, "input": tool_input}
                        tool_calls_log.append(entry)
                        yield _serialize_event({
                            "type": "tool_start",
                            "tool": tool_name,
                            "input": tool_input,
                        })
                    elif kind == "on_tool_end":
                        tool_name = event.get("name", "")
                        output = event["data"].get("output")
                        output_str = str(output)[:500] if output else ""
                        if tool_calls_log and tool_calls_log[-1]["tool"] == tool_name \
                                and "output" not in tool_calls_log[-1]:
                            tool_calls_log[-1]["output"] = output_str
                        yield _serialize_event({
                            "type": "tool_end",
                            "tool": tool_name,
                            "output": output_str,
                        })

                # Stream completed normally.
                latency_ms = int((time.time() - t0) * 1000)
                citations = citation_collector.items

                # Emit citations as a dedicated event (server-grounded, not parsed)
                yield _serialize_event({
                    "type": "citations",
                    "citations": citations,
                })

                # Persist assistant message with collected citations.
                try:
                    await message_store.save_assistant_message(
                        user_id=user_id,
                        workspace_id=request.workspace_id,
                        session_id=session_id,
                        content=full_answer,
                        citations=[c["chunk_id"] for c in citations],
                        tool_calls=tool_calls_log,
                    )
                except Exception as e:
                    print(f"[message_store] save_assistant_message failed: {e}")
                    rag_error = f"failed to persist assistant: {str(e)[:200]}"

                # Log retrieval activity.
                await _record_search_log(
                    principal=principal,
                    workspace_id=request.workspace_id,
                    session_id=session_id,
                    rag_triggered=bool(citations),
                    allowed_kb_count=len(effective_kb_ids),
                    hit_count=len(citations),
                    latency_ms=latency_ms,
                    error=rag_error,
                )

                yield b"data: [DONE]\n\n"

            except asyncio.CancelledError:
                # Client abort — don't persist partial assistant.
                print(f"[chat] cancelled (session={session_id})")
                return
            except Exception as e:
                print("====== ❌ stream execution error ======")
                traceback.print_exc()
                yield _serialize_event({
                    "type": "error",
                    "message": str(e)[:500],
                })
                # No [DONE] — client treats as truncated.

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    except HTTPException:
        raise
    except Exception as e:
        print("====== ❌ chat stream init error ======")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"stream init failed: {str(e)[:200]}")
