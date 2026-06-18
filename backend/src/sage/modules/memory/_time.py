"""Memory module 的时间工具 — 持久化与输入边界双语义。

使用约定:
- 写入(audit/lifecycle/forget_policy 等新字段)统一用 ``utc_now_iso()``
  生成带时区的 UTC ISO 字符串。
- 读取与判断(forget_engine.evaluate_forget_reason)用 ``parse_iso_utc()``
  —— 它对老数据(无时区的 ``datetime.now().isoformat()``)按 UTC 兜底,
  保证迁移期间老记忆不会因为缺时区而炸掉。
- 输入边界(REST 请求 / tool 入参 / revive 入参)用 ``validate_future_utc()``
  显式拒绝 naive 时间和过去时间。持久化模型不做 future 校验,因为过期
  TTL 必须能存能读。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


def utc_now_iso() -> str:
    """当前 UTC 时间的 ISO 8601 字符串(带 +00:00 时区)。

    所有新写入的 timestamp 字段(forgotten_at / revived_at / updated_at /
    completed_at / forget_policy.expires_at 等)都应该用这个。
    """
    return datetime.now(timezone.utc).isoformat()


def parse_iso_utc(s: str) -> datetime:
    """解析任意 ISO 字符串为 UTC datetime。

    兼容两种历史格式:
    - 带时区(新写入):直接解析后转 UTC
    - 无时区 naive(老 ``datetime.now().isoformat()`` 写入的):按 UTC 兜底,
      不抛异常。这避免了升级时所有老记忆瞬间报错。

    被 evaluate_forget_reason / 读路径使用,绝不能 raise。
    """
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def validate_future_utc(s: str) -> str:
    """输入边界校验:必须带时区且必须在未来。

    - 缺时区 → ValueError("must include timezone")
    - 已过去 → ValueError("must be in the future")

    成功时返回规范化的 UTC ISO 字符串(转 UTC 后再 isoformat)。

    用于 ForgetPolicyTTL.expires_at 在 MemoryCreateRequest /
    MemoryReviveRequest / save_memory tool 入参的校验。持久化模型
    (ForgetPolicyTTL 自己)不调这个 —— 那里允许过期值合法存读。
    """
    try:
        dt = datetime.fromisoformat(s)
    except ValueError as e:
        raise ValueError(f"expires_at not a valid ISO datetime: {s!r}") from e
    if dt.tzinfo is None:
        raise ValueError(f"expires_at must include timezone: {s!r}")
    if dt <= datetime.now(timezone.utc):
        raise ValueError(f"expires_at must be in the future: {s!r}")
    return dt.astimezone(timezone.utc).isoformat()


def in_hours_to_iso(hours: float) -> str:
    """相对小时数(向后)→ UTC ISO 字符串。

    用在 save_memory tool 的 ``expires_in_hours`` 参数:让 LLM/前端不必
    自己算 UTC ISO,后端统一基准时间。要求 hours > 0,否则得到非未来时间
    会被下游 validate_future_utc 拒绝;这里宽松接受任何正数。
    """
    if hours <= 0:
        raise ValueError(f"expires_in_hours must be positive: {hours}")
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def in_days_to_iso(days: float) -> str:
    """相对天数(向后)→ UTC ISO 字符串。同 in_hours_to_iso。"""
    if days <= 0:
        raise ValueError(f"expires_in_days must be positive: {days}")
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
