"""Memory 遗忘判定 — 双函数契约。

两个函数职责严格分离,以满足设计的三条 invariant:

1. ``is_active(value)`` —— 默认读路径的过滤函数。
   缺失 ``lifecycle`` 字段(老数据)视为 active;其他都不算 active。
   所有 search/list/get 的兜底过滤层都用它,这是 invariant #1
   "forgotten 绝不从默认检索路径泄漏" 的实现基础。

2. ``evaluate_forget_reason(value, now)`` —— 状态机判定器。
   只对已经是 active 的记忆判断"是否该转 forgotten"。带 assert 防误用,
   因为对 forgotten 记忆调用这个函数语义上没有意义。

调用方契约:必须先 ``is_active`` 才能调 ``evaluate_forget_reason``。
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sage.modules.memory._time import parse_iso_utc


def is_active(value: dict) -> bool:
    """是否处于 active 生命周期状态。

    老数据(无 lifecycle 字段)视为 active,保持向后兼容 —— 现存生产记忆
    不应因升级瞬间被排除。其他取值(``'forgotten'`` 或异常字符串)都返回
    False,即默认读路径绝不返回非 active 记忆。
    """
    return value.get("lifecycle", "active") == "active"


def evaluate_forget_reason(value: dict, now: datetime) -> Optional[str]:
    """判断一条 active 记忆此刻是否应该被遗忘,返回 reason 或 None。

    返回值即 MemoryValue.forgotten_reason 的 Literal 之一:
    ``ttl_expired`` / ``goal_completed`` / ``goal_max_age``;
    ``manual`` / ``superseded`` 不在这里产生(它们由显式 API 调用触发)。

    判定顺序:is_pinned(任何 policy 失效) → 无 policy → TTL → Goal。

    ``is_pinned=True`` 永远返回 None —— 用户钉选豁免所有自动遗忘。
    无 ``forget_policy`` 也返回 None —— 永久记忆,默认行为。

    Raises:
        AssertionError: 调用方未先 is_active 检查就调用了本函数。
    """
    assert is_active(value), (
        "evaluate_forget_reason called on non-active memory; "
        "callers must check is_active() first"
    )

    if value.get("is_pinned"):
        return None

    fp = value.get("forget_policy")
    if not fp:
        return None

    kind = fp.get("kind")
    if kind == "ttl":
        expires_at = fp.get("expires_at")
        if expires_at and parse_iso_utc(expires_at) <= now:
            return "ttl_expired"
        return None

    if kind == "goal":
        if fp.get("completed"):
            return "goal_completed"
        max_age = fp.get("max_age_days")
        created_at = value.get("created_at")
        if max_age and created_at:
            created = parse_iso_utc(created_at)
            if (now - created).days >= max_age:
                return "goal_max_age"
        return None

    # 未来扩展(counter / decay 等):未识别的 kind 视为永久记忆
    return None
