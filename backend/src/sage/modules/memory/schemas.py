"""
记忆数据结构定义
"""
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Literal, Optional, Dict, Any, List


def _get_timestamp() -> str:
    """获取当前时间戳字符串"""
    return datetime.now().isoformat()


class MemoryValue(BaseModel):
    """存储在 Store 中的记忆数据结构"""

    type: Literal["entity", "preference", "fact", "event"] = Field(
        ...,
        description="记忆类型: entity(实体), preference(偏好), fact(事实), event(事件)"
    )
    content: str = Field(..., description="记忆内容")
    keyword: str = Field(
        default="",
        description="关键词标签（用于可视化显示）"
    )
    confidence: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="置信度 0.0-1.0"
    )
    source_session: Optional[str] = Field(
        None,
        description="来源会话ID"
    )
    entities: List[str] = Field(
        default_factory=list,
        description="相关实体列表"
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="额外元数据"
    )
    # 使用字符串格式存储时间，避免 JSON 序列化问题
    created_at: str = Field(
        default_factory=_get_timestamp,
        description="创建时间"
    )
    updated_at: str = Field(
        default_factory=_get_timestamp,
        description="更新时间"
    )


class MemoryItem(BaseModel):
    """API 返回的记忆项"""

    key: str = Field(..., description="记忆唯一标识")
    namespace: tuple[str, ...] = Field(..., description="命名空间路径")
    value: MemoryValue = Field(..., description="记忆内容")


class MemorySearchResult(BaseModel):
    """记忆搜索结果"""

    key: str
    content: str
    type: str
    confidence: float
    score: Optional[float] = None
    created_at: Optional[datetime] = None


# ----- Management API schemas (new in stage11+) -----


class MemoryDetail(BaseModel):
    """Full memory record returned by /api/v1/memories.

    ``source`` is derived from ``metadata.source`` (chat / mcp / web) when
    the write call provided it; otherwise None. ``score`` is non-None only
    on similarity-ranked list responses (when ``query`` was given).
    """

    key: str
    type: Literal["entity", "preference", "fact", "event"]
    content: str
    keyword: str = ""
    confidence: float = 0.8
    source_session: Optional[str] = None
    source: Optional[str] = None
    entities: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str
    score: Optional[float] = None


class MemoryListResponse(BaseModel):
    items: List[MemoryDetail]
    total: int
    page: int
    page_size: int


class MemoryStatsResponse(BaseModel):
    total: int
    types: Dict[str, int]
    sources: Dict[str, int]
    oldest: Optional[str] = None
    newest: Optional[str] = None


class MemoryCreateRequest(BaseModel):
    content: str = Field(..., min_length=1)
    type: Literal["entity", "preference", "fact", "event"] = "fact"
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    source_session: Optional[str] = None
    entities: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None


class MemoryUpdateRequest(BaseModel):
    """All fields optional; only the non-None ones are applied."""

    content: Optional[str] = Field(None, min_length=1)
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    entities: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None
