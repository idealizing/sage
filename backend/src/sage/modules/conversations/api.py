import json
from fastapi import APIRouter, HTTPException, Request, Depends
from fastapi.responses import StreamingResponse
from sage.modules.conversations.schemas import ChatRequest, ChatResponse
from sage.modules.mcp.mcp_config import mcp_config_manager
from sage.modules.mcp.mcp_manager import mcp_manager
from sage.modules.conversations.agent import init_compiled_agent
from sage.core.database import pool
from sage.modules.auth import get_current_user
import traceback

router = APIRouter()


@router.post("/completions", response_model=ChatResponse)
async def chat_endpoint(
    request: ChatRequest,
    fastapi_request: Request,
    current_user: dict = Depends(get_current_user)
):
    try:
        user_id = current_user["id"]
        namespaced_thread_id = f"{user_id}:{request.session_id}"

        # 披露式加载：获取 MCP 名称列表，不预加载工具
        mcp_names = mcp_manager.get_mcp_names()

        # 创建 agent（不预加载 MCP 工具）
        agent = init_compiled_agent(mcp_tools=[], mcp_names=mcp_names, user_id=user_id)

        config = {"configurable": {"thread_id": namespaced_thread_id}}
        inputs = {"messages": [("user", request.message)]}

        result = await agent.ainvoke(inputs, config=config)

        final_answer = result["messages"][-1].content
        return ChatResponse(answer=final_answer, status="success")

    except Exception as e:
        print("====== ❌ Agent 执行崩溃 ======")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="AI 思考时遇到了网络波动，请重试")


@router.post("/completions/stream")
async def chat_stream_endpoint(
    request: ChatRequest,
    fastapi_request: Request,
    current_user: dict = Depends(get_current_user)
):
    try:
        user_id = current_user["id"]
        namespaced_thread_id = f"{user_id}:{request.session_id}"

        # 披露式加载：获取 MCP 名称列表和所有工具
        mcp_names = mcp_manager.get_mcp_names()
        mcp_tools = mcp_manager.get_all_tools()

        # 创建 agent，传入 MCP 工具（Agent 可通过 list_mcp_tools 发现）
        agent = init_compiled_agent(mcp_tools=mcp_tools, mcp_names=mcp_names, user_id=user_id)

        config = {"configurable": {"thread_id": namespaced_thread_id}}
        inputs = {"messages": [("user", request.message)]}

        print(f"🔍 User: {user_id}, Session ID: {request.session_id}")
        print(f"🔍 MCP 服务: {mcp_names}")
        print(f"🔍 MCP 工具数: {len(mcp_tools)}")

        async def event_generator():
            try:
                from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
                checkpointer = AsyncPostgresSaver(pool)
                saved_state = await checkpointer.aget_tuple(config)

                if saved_state and saved_state.checkpoint:
                    channel_values = saved_state.checkpoint.get('channel_values', {})
                    messages = channel_values.get('messages', [])
                    print(f"🔍 历史消息数: {len(messages)}")

                async for event in agent.astream_events(inputs, config, version="v2"):
                    if await fastapi_request.is_disconnected():
                        print(f"⚠️ 客户端断开 (Session: {request.session_id})")
                        break

                    kind = event["event"]
                    data = {}

                    if kind == "on_chat_model_stream":
                        chunk = event["data"].get("chunk")
                        if chunk and hasattr(chunk, "content") and chunk.content:
                            data["type"] = "token"
                            data["content"] = chunk.content
                            yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

                    elif kind == "on_tool_start":
                        data["type"] = "tool_start"
                        data["tool"] = event["name"]
                        data["input"] = event["data"].get("input")
                        yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

                    elif kind == "on_tool_end":
                        data["type"] = "tool_end"
                        data["tool"] = event["name"]
                        data["output"] = str(event["data"].get("output", ""))[:500]
                        yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

                yield "data: [DONE]\n\n"

            except Exception as e:
                print("====== ❌ 流式执行崩溃 ======")
                traceback.print_exc()
                error_data = {"type": "error", "message": "生成中断，请重试"}
                yield f"data: {json.dumps(error_data, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no"
            }
        )

    except Exception as e:
        print("====== ❌ 初始化流式 Agent 崩溃 ======")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail="流式初始化失败")
