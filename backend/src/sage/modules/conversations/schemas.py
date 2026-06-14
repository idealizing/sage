from typing import List, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Unified Chat request body. All Chat (with or without RAG) goes here."""

    message: str = Field(..., min_length=1, max_length=10000,
                         description="用户消息内容,图片 URL 可直接拼在文本里")
    session_id: str = Field(..., description="客户端生成的会话 UUID")
    workspace_id: str = Field(..., description="当前工作空间 UUID,用于权限隔离")
    knowledge_base_ids: Optional[List[str]] = Field(
        default=None,
        description="可选:限定检索的 KB 范围(子集校验)。不传=workspace 内全部可访问 KB",
    )
    images: Optional[List[str]] = Field(
        default=None,
        description="可选:图片 URL 列表,Agent 用 image_understanding 工具识别",
    )


class ChatResponse(BaseModel):
    """Legacy non-streaming response. Kept for compatibility with clients that
    ignore streaming. Will be removed in rc.2 once stream-only is enforced."""

    answer: str
    status: str = "success"