"""
记忆数据结构定义。

模型分两层:
- 持久化模型(MemoryValue / ForgetPolicy*):langgraph store 的 JSONB value
  形状,只校验"格式与结构",不校验"语义合法"(过期 TTL 必须能存能读)。
- 输入模型(Memory*Request):API/tool 边界,叠加 future-time 校验、
  type↔policy 互斥校验。

向后兼容:所有新字段带默认值,现存记忆 load 后默认是 active 永久。
"""
from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator, model_validator

from sage.modules.memory._time import (
    in_days_to_iso,
    in_hours_to_iso,
    utc_now_iso,
    validate_future_utc,
)


def _get_timestamp() -> str:
    """新写入的默认 timestamp(带 tz 的 UTC ISO)。

    历史 ``datetime.now().isoformat()`` 是 naive,新代码统一带 tz;
    forget_engine 的 parse_iso_utc 兼容老 naive 数据,不影响读路径。
    """
    return utc_now_iso()


# -----------------------------------------------------------------------------
# 持久化模型 — ForgetPolicy
# -----------------------------------------------------------------------------


class ForgetPolicyTTL(BaseModel):
    """时间型遗忘:到了 expires_at 自动转 forgotten。

    持久化层只校验 "可解析为 datetime",不校验 future —— 已过期的 TTL
    必须能存(为了能读出来 transition)、能读(详情抽屉、revive 时引用)。
    Future 校验只在输入边界做(MemoryCreateRequest / save_memory tool / revive)。
    """

    kind: Literal["ttl"] = "ttl"
    expires_at: str = Field(..., description="ISO 8601 时间戳;输入边界要求带 tz 且未来")

    @field_validator("expires_at")
    @classmethod
    def _parseable(cls, v: str) -> str:
        # 仅校验"可解析",不要求 tz、不要求 future
        try:
            datetime.fromisoformat(v)
        except ValueError as e:
            raise ValueError(f"expires_at must be ISO 8601: {v!r}") from e
        return v


class ForgetPolicyGoal(BaseModel):
    """目标型遗忘:goal_description 描述何为完成,completed=True 时立即
    transition;未完成超过 max_age_days 也兜底转 forgotten。

    与 ``MemoryValue.type='goal'`` 双向绑定 —— 见 MemoryValue.model_validator。
    """

    kind: Literal["goal"] = "goal"
    goal_description: str = Field(..., min_length=1, description="自然语言描述目标完成的条件")
    completed: bool = Field(default=False, description="是否已完成;True 时下次读触发遗忘")
    completed_at: Optional[str] = Field(default=None, description="完成时间 ISO")
    max_age_days: int = Field(
        default=90, ge=1,
        description="兜底:超过此天数(基于 created_at)自动 goal_max_age 遗忘",
    )


# Pydantic discriminated union by 'kind'
ForgetPolicy = Annotated[
    Union[ForgetPolicyTTL, ForgetPolicyGoal],
    Field(discriminator="kind"),
]


# -----------------------------------------------------------------------------
# 持久化模型 — MemoryValue
# -----------------------------------------------------------------------------


class MemoryValue(BaseModel):
    """存储在 langgraph store 的 ``value`` JSONB 列里的记忆数据结构。

    五种 type:
      - entity / preference / fact / event:历史四类,默认永久记忆
      - goal(rc.2 新增):任务/计划/提醒类,必须配 ForgetPolicyGoal

    生命周期字段全部带默认值,老记忆 load 后自动是
    ``lifecycle='active' / forget_policy=None / is_pinned=False``,
    行为与升级前一致。
    """

    type: Literal["entity", "preference", "fact", "event", "goal"] = Field(
        ..., description="记忆类型;'goal' 要求 forget_policy.kind='goal'"
    )
    content: str = Field(..., description="记忆内容")
    keyword: str = Field(default="", description="关键词标签(用于可视化显示)")
    confidence: float = Field(default=0.8, ge=0.0, le=1.0, description="置信度 0.0-1.0")
    source_session: Optional[str] = Field(None, description="来源会话ID")
    entities: List[str] = Field(default_factory=list, description="相关实体列表")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="额外元数据")
    created_at: str = Field(default_factory=_get_timestamp, description="创建时间")
    updated_at: str = Field(default_factory=_get_timestamp, description="更新时间")

    # ----- 生命周期字段(rc.2 新增,默认值兼容老数据)-----

    lifecycle: Literal["active", "forgotten"] = Field(
        default="active",
        description="生命周期状态;forgotten 不会出现在默认检索结果",
    )
    forget_policy: Optional[ForgetPolicy] = Field(
        default=None,
        description="遗忘策略;None 表示永久记忆",
    )
    forgotten_at: Optional[str] = Field(default=None, description="转 forgotten 的时间")
    forgotten_reason: Optional[
        Literal["ttl_expired", "goal_completed", "goal_max_age", "manual", "superseded"]
    ] = Field(default=None, description="转 forgotten 的原因")
    superseded_by: Optional[str] = Field(
        default=None,
        description="被新记忆取代时,指向新记忆的 key(forgotten_reason='superseded' 时设置)",
    )
    is_pinned: bool = Field(
        default=False,
        description="用户钉选,豁免所有自动遗忘条件;但 manual forget 仍可生效",
    )
    revived_at: Optional[str] = Field(
        default=None,
        description="最近一次 revive 的时间;诊断用,可重复设置",
    )

    @model_validator(mode="after")
    def _check_goal_invariant(self):
        """type='goal' ↔ forget_policy.kind='goal' 双向强制。

        防止半成品状态(type=goal 但没 policy / 反之),保证下游
        mark_goal_completed 等只对真正的 goal 记忆生效。
        """
        is_goal_type = self.type == "goal"
        is_goal_policy = isinstance(self.forget_policy, ForgetPolicyGoal)
        if is_goal_type and not is_goal_policy:
            raise ValueError("type='goal' 必须配 ForgetPolicyGoal(kind='goal')")
        if is_goal_policy and not is_goal_type:
            raise ValueError("ForgetPolicyGoal 仅可用于 type='goal'")
        return self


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


# -----------------------------------------------------------------------------
# Management API schemas (扩展生命周期字段)
# -----------------------------------------------------------------------------


class MemoryDetail(BaseModel):
    """``/api/v1/memories`` 返回的完整记忆详情。

    ``source`` 由 ``metadata.source`` 派生;``score`` 仅在带 query 的
    list 响应里非 None。生命周期相关字段(lifecycle / forget_policy /
    forgotten_at / forgotten_reason / is_pinned / revived_at)都对前端
    可见,给详情抽屉、徽章和按钮用。
    """

    key: str
    type: Literal["entity", "preference", "fact", "event", "goal"]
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

    # 生命周期字段(全部 Optional,序列化时缺失即 null)
    lifecycle: Literal["active", "forgotten"] = "active"
    forget_policy: Optional[Dict[str, Any]] = None  # 序列化后的 dict,前端按 kind 分支渲染
    forgotten_at: Optional[str] = None
    forgotten_reason: Optional[str] = None
    superseded_by: Optional[str] = None
    is_pinned: bool = False
    revived_at: Optional[str] = None


class MemoryListResponse(BaseModel):
    items: List[MemoryDetail]
    total: int
    page: int
    page_size: int


class MemoryStatsResponse(BaseModel):
    """统计响应。``total`` 仍是全量(active+forgotten),
    ``active_total`` / ``forgotten_total`` / ``pinned_count`` 是细分。
    types/sources 仅统计 active 记忆(forgotten 通常不应该计入业务面板)。
    """

    total: int
    active_total: int = 0
    forgotten_total: int = 0
    pinned_count: int = 0
    types: Dict[str, int] = Field(default_factory=dict)
    sources: Dict[str, int] = Field(default_factory=dict)
    oldest: Optional[str] = None
    newest: Optional[str] = None


class MemoryCreateRequest(BaseModel):
    """``POST /memories`` 请求。

    时间表达三选一(互斥):``expires_at`` / ``expires_in_hours`` /
    ``expires_in_days`` —— 后两个对 LLM 友好,后端转换并写到 forget_policy。
    若调用方直接传完整 ``forget_policy``,优先级高于三个 expires_*。
    """

    content: str = Field(..., min_length=1)
    type: Literal["entity", "preference", "fact", "event", "goal"] = "fact"
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    source_session: Optional[str] = None
    entities: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None
    is_pinned: bool = False

    # 生命周期 — 三种输入互斥(从最具体到最方便)
    forget_policy: Optional[ForgetPolicy] = None
    expires_at: Optional[str] = None       # 完整 ISO with tz
    expires_in_hours: Optional[float] = None
    expires_in_days: Optional[float] = None

    @model_validator(mode="after")
    def _resolve_ttl_input(self):
        """把三个 expires_* 收敛到 ``forget_policy``。

        互斥规则(rc.2 优化:更严格)
        - ``forget_policy`` 与 ``expires_at/expires_in_hours/expires_in_days``
          **完全互斥**:传 forget_policy 时不允许传任何 expires_*(不再是
          "policy 优先,expires 被忽略")。否则用户混传会得到不符合预期的
          结果(例如 forget_policy={ttl 30 天} 但 expires_in_days=7,
          实际生效是哪个?现在显式拒绝,要求二选一)。
        - 三个 expires_* 之间互斥,只能传一个。
        - ``type='goal'`` 必须用 ForgetPolicyGoal,不能用 expires_*。
        """
        expires_provided = [
            v for v in (self.expires_at, self.expires_in_hours, self.expires_in_days)
            if v is not None
        ]

        if self.type == "goal":
            if expires_provided:
                raise ValueError("type='goal' 不能用 TTL 参数;请提供 forget_policy=ForgetPolicyGoal")
            if not isinstance(self.forget_policy, ForgetPolicyGoal):
                raise ValueError("type='goal' 必须传 forget_policy(kind='goal')")
            return self

        if self.forget_policy is not None:
            # 严格互斥:有 forget_policy 时,不允许同时传 expires_*
            if expires_provided:
                raise ValueError(
                    "forget_policy 与 expires_at/expires_in_hours/expires_in_days 互斥,"
                    "只能传一种"
                )
            # 用户直接传完整 policy;若是 TTL 校验 future
            if isinstance(self.forget_policy, ForgetPolicyTTL):
                self.forget_policy = ForgetPolicyTTL(
                    expires_at=validate_future_utc(self.forget_policy.expires_at)
                )
            return self

        # 没传 policy 时,从 expires_* 派生
        if not expires_provided:
            return self  # 永久记忆
        if len(expires_provided) > 1:
            raise ValueError("expires_at / expires_in_hours / expires_in_days 互斥,只能传一个")

        if self.expires_at is not None:
            iso = validate_future_utc(self.expires_at)
        elif self.expires_in_hours is not None:
            iso = in_hours_to_iso(self.expires_in_hours)
        else:  # expires_in_days
            iso = in_days_to_iso(self.expires_in_days)
        self.forget_policy = ForgetPolicyTTL(expires_at=iso)
        return self


class MemoryUpdateRequest(BaseModel):
    """``PATCH /memories/{key}``。所有字段 Optional,仅非 None 的应用。

    生命周期相关:``forget_policy`` 可重置(传 None 显式清空也可,但 pydantic
    Optional 默认无法区分"未传"与"传 None";这里约定:不传该字段 = 不改动,
    要清空 policy 请用 revive(clear_policy=True) 或单独的 endpoint)。
    """

    content: Optional[str] = Field(None, min_length=1)
    confidence: Optional[float] = Field(None, ge=0.0, le=1.0)
    entities: Optional[List[str]] = None
    metadata: Optional[Dict[str, Any]] = None
    forget_policy: Optional[ForgetPolicy] = None
    is_pinned: Optional[bool] = None

    @model_validator(mode="after")
    def _check_ttl_future(self):
        """更新 TTL policy 时同样校验 future。"""
        if isinstance(self.forget_policy, ForgetPolicyTTL):
            self.forget_policy = ForgetPolicyTTL(
                expires_at=validate_future_utc(self.forget_policy.expires_at)
            )
        return self


class MemoryReviveRequest(BaseModel):
    """``POST /memories/{key}/revive``。

    针对 TTL 类记忆,``new_expires_at`` / ``new_expires_in_days`` /
    ``clear_policy`` / ``pin_after_revive`` 必须至少一个为真,否则
    revive 后 policy 仍指向过期时间,下次读会立刻又被 forgotten —— 这是
    invariant #3 在 API 层的强制。Service 层 revive 也会做同样校验。
    """

    new_expires_at: Optional[str] = None
    new_expires_in_days: Optional[float] = None
    clear_policy: bool = False
    pin_after_revive: bool = False

    @model_validator(mode="after")
    def _validate_new_expires(self):
        if self.new_expires_at is not None and self.new_expires_in_days is not None:
            raise ValueError("new_expires_at 与 new_expires_in_days 互斥")
        if self.new_expires_at is not None:
            self.new_expires_at = validate_future_utc(self.new_expires_at)
        if self.new_expires_in_days is not None:
            # 校验正数(in_days_to_iso 内部也校验,这里早抛错,reason 更清晰)
            if self.new_expires_in_days <= 0:
                raise ValueError("new_expires_in_days must be positive")
        return self


class MemoryForgetRequest(BaseModel):
    """``POST /memories/{key}/forget``。可选 reason,默认 'manual'。"""

    reason: Literal["manual", "superseded"] = "manual"
    superseded_by: Optional[str] = None
