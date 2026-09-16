"""Application service for the streaming chat workflow."""

from __future__ import annotations

import asyncio
import logging

import anyio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from sage.modules.conversations.agent import init_compiled_agent
from sage.modules.conversations.message_store import message_store
from sage.modules.conversations.rag_tool import CitationCollector, create_rag_tool
from sage.modules.knowledge.services.principal import Principal
from sage.modules.mcp.mcp_manager import mcp_manager

logger = logging.getLogger(__name__)

StreamEvent = dict[str, Any]
DisconnectCheck = Callable[[], Awaitable[bool]]


class ChatService:
    """Own chat history, tools, model streaming, and message persistence."""

    async def stream(
        self,
        *,
        user_id: str,
        session_id: str,
        message: str,
        images: list[str] | None,
        is_disconnected: DisconnectCheck,
    ) -> AsyncIterator[StreamEvent]:
        citations = CitationCollector()
        answer_parts: list[str] = []
        tool_calls: list[dict[str, str]] = []
        active_tools: dict[str, dict[str, str]] = {}
        completed = False
        saved = False
        user_saved = False
        try:
            messages = await self._messages(
                user_id=user_id, session_id=session_id,
                current_message=message, images=images,
            )
            await message_store.save_user_message(
                user_id=user_id, session_id=session_id, content=message, images=images,
            )
            user_saved = True
            agent = init_compiled_agent(
                mcp_tools=mcp_manager.get_all_tools(),
                mcp_names=mcp_manager.get_mcp_names(),
                user_id=user_id,
                rag_tool=create_rag_tool(
                    principal=Principal.user(user_id, source="chat"),
                    citation_collector=citations, session_id=session_id,
                ),
            )
            async for model_event in agent.astream_events(
                {"messages": messages}, config={}, version="v2",
            ):
                if await is_disconnected():
                    return
                event_type = model_event.get("event")
                if event_type == "on_chat_model_stream":
                    chunk = model_event.get("data", {}).get("chunk")
                    content = getattr(chunk, "content", "")
                    if isinstance(content, str) and content:
                        answer_parts.append(content)
                        yield {"type": "token", "content": content}
                elif event_type == "on_tool_start":
                    name = str(model_event.get("name", ""))
                    call = {"tool": name, "status": "running"}
                    tool_calls.append(call)
                    active_tools[str(model_event.get("run_id", name))] = call
                    yield {
                        "type": "tool_start", "tool": name,
                        "input": model_event.get("data", {}).get("input", {}),
                    }
                elif event_type == "on_tool_end":
                    name = str(model_event.get("name", ""))
                    call = active_tools.pop(str(model_event.get("run_id", name)), None)
                    if call:
                        call["status"] = "complete"
                    yield {"type": "tool_end", "tool": name}
            completed = True
        except asyncio.CancelledError:
            logger.info("chat stream cancelled user_id=%s session_id=%s", user_id, session_id)
            raise
        except Exception:
            logger.exception("chat stream failed user_id=%s session_id=%s", user_id, session_id)
            yield {"type": "error", "message": "生成失败，请稍后重试" if user_saved else "消息加载或保存失败"}
        finally:
            # Keep already delivered text when a browser stops/disconnects.
            # Shield the short persistence step from ASGI cancellation, with a bound.
            for call in active_tools.values():
                call["status"] = "interrupted"
            if user_saved and (answer_parts or tool_calls or completed):
                with anyio.move_on_after(5, shield=True):
                    try:
                        await message_store.save_assistant_message(
                            user_id=user_id, session_id=session_id,
                            content="".join(answer_parts), citations=citations.items,
                            tool_calls=tool_calls,
                        )
                        saved = True
                    except Exception:
                        logger.exception("failed to persist assistant message")
        if completed:
            if not saved:
                yield {"type": "error", "message": "回复保存失败，请稍后重试"}
            else:
                yield {"type": "citations", "citations": citations.items}
                yield {"type": "done"}

    async def _messages(
        self,
        *,
        user_id: str,
        session_id: str,
        current_message: str,
        images: list[str] | None,
    ) -> list[BaseMessage]:
        history = await message_store.load_recent(
            user_id=user_id,
            session_id=session_id,
            limit=20,
        )
        messages: list[BaseMessage] = [
            HumanMessage(content=self._human_content(item["content"], item.get("tool_calls")))
            if item["role"] == "user"
            else AIMessage(content=item["content"])
            for item in history
            if item["role"] in {"user", "assistant"}
        ]
        messages.append(HumanMessage(content=self._human_content(current_message, {"images": images})))
        return messages

    @staticmethod
    def _human_content(content: str, metadata: object) -> str:
        # The text model delegates images to image_understanding; preserve URLs
        # in history as well as the current turn so follow-up questions work.
        images = metadata.get("images") if isinstance(metadata, dict) else None
        if isinstance(images, list):
            links = [url for url in images if isinstance(url, str)]
            if links:
                return content + "\n" + "\n".join(
                    f"[图片 {index}]: {url}" for index, url in enumerate(links, start=1)
                )
        return content


chat_service = ChatService()
