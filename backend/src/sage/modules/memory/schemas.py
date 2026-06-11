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
