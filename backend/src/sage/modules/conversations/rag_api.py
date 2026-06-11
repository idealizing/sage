"""Chat API with RAG integration and citations"""
import json
import uuid
from typing import List, Optional, Dict, Any

from fastapi import APIRouter, Depends, HTTPException, status, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from datetime import datetime

from sage.modules.auth import get_current_user
from sage.core.database import pool
from sage.modules.knowledge.services.permission_service import permission_service
from sage.modules.knowledge.services.hybrid_retrieval import hybrid_retrieval
from sage.modules.knowledge.services.citation_service import citation_service
from sage.modules.knowledge.services.embedding_service import embedding_service
from sage.core.settings import settings


router = APIRouter(prefix="/chat-rag", tags=["Chat-RAG"])


class ChatRAGRequest(BaseModel):
    """Chat with RAG request"""
    message: str = Field(..., min_length=1, max_length=10000)
    session_id: Optional[str] = None
    knowledge_base_ids: List[str] = Field(..., min_items=1)
    top_k: int = Field(3, ge=1, le=20)
    use_citations: bool = True
    # Note: system_prompt is not exposed to clients for security
    # Custom prompts must be configured server-side


class CitationResponse(BaseModel):
    """Citation response"""
    chunk_id: str
    document_id: str
    filename: str
    content: str
    page_start: int
    page_end: int
    score: float
    search_type: str


class ChatRAGResponse(BaseModel):
    """Chat with RAG response"""
    answer: str
    session_id: str
    citations: List[CitationResponse]
    query_time_ms: int


@router.post("", response_model=ChatRAGResponse)
async def chat_with_rag(
    request: ChatRAGRequest,
    current_user: dict = Depends(get_current_user)
):
    """Chat with RAG knowledge base (non-streaming)"""
    import time
    start_time = time.time()

    user_id = current_user["id"]

    # Verify access to knowledge bases
    for kb_id in request.knowledge_base_ids:
        if not await permission_service.can_access_knowledge_base(user_id, kb_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"No access to knowledge base {kb_id}"
            )

    # Generate or use session_id (加 user_id 前缀做隔离)
    raw_session_id = request.session_id or str(uuid.uuid4())
    session_id = f"{user_id}:{raw_session_id}"

    # Save user message
    await citation_service.save_message(session_id, "user", request.message)

    # Perform RAG retrieval
    search_result = await hybrid_retrieval.search(
        query=request.message,
        knowledge_base_ids=request.knowledge_base_ids,
        top_k=request.top_k
    )

    # Format context from retrieval results
    context_parts = []
    citations = []

    for chunk in search_result.chunks:
        # Get document filename
        async with pool.connection() as conn:
            doc_result = await conn.execute(
                "SELECT filename FROM documents WHERE id = %s",
                (chunk.document_id,)
            )
            doc_row = await doc_result.fetchone()
            filename = doc_row[0] if doc_row else "未知文件"

        context_parts.append(
            f"【文档】{filename} (第{chunk.page_start}页)\n{chunk.content}"
        )

        if request.use_citations:
            citations.append({
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "knowledge_base_id": chunk.knowledge_base_id,
                "content": chunk.content,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "score": chunk.score,
                "search_type": chunk.search_type
            })

    # Build prompt with context
    context = "\n\n".join(context_parts)
    # Fixed system prompt - client cannot override for security
    SYSTEM_PROMPT = """你是一个专业的知识库问答助手。
请根据提供的上下文信息回答用户的问题。
如果上下文中没有相关信息，请如实告知用户。
请在回答中引用相关来源。"""

    prompt = f"""{SYSTEM_PROMPT}

上下文信息：
{context}

用户问题：{request.message}

请根据以上上下文回答用户的问题。"""

    # Call LLM - use centralized LLM configuration
    try:
        from sage.modules.conversations.agent import DeepSeekChatOpenAI
        from langchain_core.messages import HumanMessage

        # Use centralized LLM configuration from environment
        model_name = settings.chat_model

        llm = DeepSeekChatOpenAI(
            model=model_name,
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key,
            temperature=0.7,
            max_tokens=2000
        )

        messages = [HumanMessage(content=prompt)]
        response = await llm.ainvoke(messages)
        answer = response.content

    except Exception as e:
        print(f"LLM调用失败: {e}")
        answer = "抱歉，处理您的请求时遇到了问题，请稍后重试。"

    # Save assistant message with citations
    await citation_service.save_message(
        session_id, "assistant", answer,
        citations if request.use_citations else None
    )

    # Format citations for response
    citations_response = await citation_service.format_citations_for_response([
        type('Citation', (), c)(
            chunk_id=c["chunk_id"],
            document_id=c["document_id"],
            knowledge_base_id=c["knowledge_base_id"],
            content=c["content"],
            page_start=c["page_start"],
            page_end=c["page_end"],
            score=c["score"],
            search_type=c["search_type"]
        )
        for c in citations
    ])

    query_time_ms = int((time.time() - start_time) * 1000)

    return ChatRAGResponse(
        answer=answer,
        session_id=session_id,
        citations=citations_response,
        query_time_ms=query_time_ms
    )


@router.post("/stream")
async def chat_with_rag_stream(
    request: ChatRAGRequest,
    current_user: dict = Depends(get_current_user),
    fastapi_request: Request = None
):
    """Chat with RAG knowledge base (streaming)"""
    user_id = current_user["id"]

    # Verify access to knowledge bases
    for kb_id in request.knowledge_base_ids:
        if not await permission_service.can_access_knowledge_base(user_id, kb_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"No access to knowledge base {kb_id}"
            )

    # Generate or use session_id (加 user_id 前缀做隔离)
    raw_session_id = request.session_id or str(uuid.uuid4())
    session_id = f"{user_id}:{raw_session_id}"

    # Save user message
    await citation_service.save_message(session_id, "user", request.message)

    # Perform RAG retrieval
    search_result = await hybrid_retrieval.search(
        query=request.message,
        knowledge_base_ids=request.knowledge_base_ids,
        top_k=request.top_k
    )

    # Format context from retrieval results
    context_parts = []
    citations = []

    for chunk in search_result.chunks:
        async with pool.connection() as conn:
            doc_result = await conn.execute(
                "SELECT filename FROM documents WHERE id = %s",
                (chunk.document_id,)
            )
            doc_row = await doc_result.fetchone()
            filename = doc_row[0] if doc_row else "未知文件"

        context_parts.append(
            f"【文档】{filename} (第{chunk.page_start}页)\n{chunk.content}"
        )

        if request.use_citations:
            citations.append({
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "knowledge_base_id": chunk.knowledge_base_id,
                "content": chunk.content,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "score": chunk.score,
                "search_type": chunk.search_type
            })

    # Build prompt with context
    context = "\n\n".join(context_parts)
    system_prompt = request.system_prompt or """你是一个专业的知识库问答助手。
请根据提供的上下文信息回答用户的问题。
如果上下文中没有相关信息，请如实告知用户。
请在回答中引用相关来源。"""

    prompt = f"""{system_prompt}

上下文信息：
{context}

用户问题：{request.message}

请根据以上上下文回答用户的问题。"""

    async def event_generator():
        try:
            from sage.modules.conversations.agent import DeepSeekChatOpenAI
            from langchain_core.messages import HumanMessage

            llm = DeepSeekChatOpenAI(
                model="deepseek-chat",
                temperature=0.7,
                max_tokens=2000,
                streaming=True
            )

            # Stream LLM response
            full_answer = ""
            async for chunk in llm.astream([HumanMessage(content=prompt)]):
                if chunk.content:
                    full_answer += chunk.content
                    data = {"type": "token", "content": chunk.content}
                    yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

            # Yield citations at the end
            citations_response = await citation_service.format_citations_for_response([
                type('Citation', (), c)(
                    chunk_id=c["chunk_id"],
                    document_id=c["document_id"],
                    knowledge_base_id=c["knowledge_base_id"],
                    content=c["content"],
                    page_start=c["page_start"],
                    page_end=c["page_end"],
                    score=c["score"],
                    search_type=c["search_type"]
                )
                for c in citations
            ])

            data = {
                "type": "citations",
                "citations": citations_response,
                "session_id": session_id
            }
            yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

            # Save final message
            await citation_service.save_message(
                session_id, "assistant", full_answer,
                citations if request.use_citations else None
            )

            yield "data: [DONE]\n\n"

        except Exception as e:
            print(f"Stream error: {e}")
            error_data = {"type": "error", "message": str(e)}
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


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(
    session_id: str,
    limit: int = 50,
    current_user: dict = Depends(get_current_user)
):
    """Get chat messages for a session with ownership check"""
    user_id = current_user["id"]
    messages = await citation_service.get_session_messages(session_id, user_id, limit)

    return {
        "session_id": session_id,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "citations": [
                    {
                        "chunk_id": c.chunk_id,
                        "document_id": c.document_id,
                        "content": c.content[:100],
                        "page_start": c.page_start,
                        "page_end": c.page_end
                    }
                    for c in m.citations
                ],
                "created_at": m.created_at.isoformat()
            }
            for m in messages
        ]
    }