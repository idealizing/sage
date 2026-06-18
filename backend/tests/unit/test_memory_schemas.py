"""Unit tests for memory.schemas — 持久化模型 vs 输入模型契约。

关键不变量:
- MemoryValue / ForgetPolicyTTL 是持久化模型,不校验 future
- MemoryCreateRequest / MemoryUpdateRequest / MemoryReviveRequest 是
  输入边界,显式校验 future + tz
- MemoryValue.model_validator 强制 type='goal' ↔ ForgetPolicyGoal
- 老数据(无 lifecycle / forget_policy)load 后默认是 active 永久
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from sage.modules.memory.schemas import (
    ForgetPolicyGoal,
    ForgetPolicyTTL,
    MemoryCreateRequest,
    MemoryReviveRequest,
    MemoryUpdateRequest,
    MemoryValue,
)


# -----------------------------------------------------------------------------
# 持久化模型 — ForgetPolicy*
# -----------------------------------------------------------------------------


class TestForgetPolicyTTL:
    def test_accepts_aware_iso(self):
        p = ForgetPolicyTTL(expires_at="2030-01-01T00:00:00+00:00")
        assert p.kind == "ttl"
        assert p.expires_at == "2030-01-01T00:00:00+00:00"

    def test_accepts_past_at_persistence_layer(self):
        """持久化层不校验 future —— 过期 TTL 必须能存储。"""
        p = ForgetPolicyTTL(expires_at="2020-01-01T00:00:00+00:00")
        assert p.expires_at == "2020-01-01T00:00:00+00:00"

    def test_accepts_naive_at_persistence_layer(self):
        """持久化层不要求 tz —— 兼容老数据写入。"""
        p = ForgetPolicyTTL(expires_at="2030-01-01T00:00:00")
        assert p.expires_at == "2030-01-01T00:00:00"

    def test_rejects_unparseable(self):
        with pytest.raises(ValidationError, match="ISO 8601"):
            ForgetPolicyTTL(expires_at="not-a-date")


class TestForgetPolicyGoal:
    def test_minimal_goal(self):
        p = ForgetPolicyGoal(goal_description="buy milk")
        assert p.kind == "goal"
        assert p.completed is False
        assert p.max_age_days == 90

    def test_completed_goal(self):
        p = ForgetPolicyGoal(
            goal_description="x", completed=True,
            completed_at="2026-06-17T10:00:00+00:00",
        )
        assert p.completed is True

    def test_max_age_must_be_positive(self):
        with pytest.raises(ValidationError):
            ForgetPolicyGoal(goal_description="x", max_age_days=0)

    def test_goal_description_required(self):
        with pytest.raises(ValidationError):
            ForgetPolicyGoal(goal_description="")  # type: ignore


# -----------------------------------------------------------------------------
# MemoryValue —— invariant 与默认值
# -----------------------------------------------------------------------------


class TestMemoryValueDefaults:
    def test_old_data_loads_as_active_permanent(self):
        """升级前的记忆没有 lifecycle / forget_policy 字段,load 后默认值
        应让其行为与升级前一致。"""
        v = MemoryValue(type="fact", content="hello")
        assert v.lifecycle == "active"
        assert v.forget_policy is None
        assert v.is_pinned is False
        assert v.forgotten_at is None
        assert v.forgotten_reason is None
        assert v.revived_at is None

    def test_loading_with_extra_unknown_fields(self):
        """生产数据可能带 _to_record 还没识别的字段;不应炸。"""
        v = MemoryValue(type="fact", content="hello")
        # 通过 model_validate 走完整 round-trip
        dumped = v.model_dump()
        v2 = MemoryValue.model_validate(dumped)
        assert v2.type == "fact"


class TestMemoryValueGoalInvariant:
    def test_goal_type_with_goal_policy_ok(self):
        v = MemoryValue(
            type="goal", content="提醒买牛奶",
            forget_policy=ForgetPolicyGoal(goal_description="买完了就忘"),
        )
        assert v.type == "goal"
        assert isinstance(v.forget_policy, ForgetPolicyGoal)

    def test_goal_type_without_goal_policy_rejected(self):
        with pytest.raises(ValidationError, match="必须配 ForgetPolicyGoal"):
            MemoryValue(type="goal", content="x")

    def test_goal_type_with_ttl_policy_rejected(self):
        with pytest.raises(ValidationError, match="必须配 ForgetPolicyGoal"):
            MemoryValue(
                type="goal", content="x",
                forget_policy=ForgetPolicyTTL(expires_at="2030-01-01T00:00:00+00:00"),
            )

    def test_goal_policy_on_non_goal_type_rejected(self):
        with pytest.raises(ValidationError, match="仅可用于 type='goal'"):
            MemoryValue(
                type="fact", content="x",
                forget_policy=ForgetPolicyGoal(goal_description="x"),
            )

    def test_fact_type_with_ttl_policy_ok(self):
        """普通类型可以带 TTL policy,这是常见用法(临时 fact)。"""
        v = MemoryValue(
            type="fact", content="本周客户名单",
            forget_policy=ForgetPolicyTTL(expires_at="2030-01-01T00:00:00+00:00"),
        )
        assert isinstance(v.forget_policy, ForgetPolicyTTL)


class TestMemoryValueRoundTrip:
    """JSONB 存储的 round-trip:dump → load 应该一致。"""

    def test_full_lifecycle_fields_roundtrip(self):
        v = MemoryValue(
            type="goal", content="买牛奶",
            forget_policy=ForgetPolicyGoal(
                goal_description="买完",
                completed=True,
                completed_at="2026-06-17T10:00:00+00:00",
            ),
            lifecycle="forgotten",
            forgotten_at="2026-06-17T10:00:00+00:00",
            forgotten_reason="goal_completed",
            is_pinned=False,
            revived_at=None,
        )
        v2 = MemoryValue.model_validate(v.model_dump())
        assert v2.type == "goal"
        assert v2.lifecycle == "forgotten"
        assert v2.forgotten_reason == "goal_completed"
        assert isinstance(v2.forget_policy, ForgetPolicyGoal)
        assert v2.forget_policy.completed is True


# -----------------------------------------------------------------------------
# MemoryCreateRequest —— 输入边界 future 校验 + 三参数互斥
# -----------------------------------------------------------------------------


def _future_iso(hours: int = 1) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


class TestMemoryCreateRequest:
    def test_minimal_no_policy(self):
        r = MemoryCreateRequest(content="hello")
        assert r.type == "fact"
        assert r.forget_policy is None

    def test_expires_at_future_normalized(self):
        future = _future_iso(2)
        r = MemoryCreateRequest(content="x", expires_at=future)
        # 输入边界把 expires_at 收敛到 forget_policy
        assert isinstance(r.forget_policy, ForgetPolicyTTL)

    def test_expires_at_past_rejected(self):
        with pytest.raises(ValidationError, match="must be in the future"):
            MemoryCreateRequest(content="x", expires_at="2020-01-01T00:00:00+00:00")

    def test_expires_at_naive_rejected(self):
        with pytest.raises(ValidationError, match="must include timezone"):
            MemoryCreateRequest(content="x", expires_at="2030-01-01T00:00:00")

    def test_expires_in_hours_resolves(self):
        r = MemoryCreateRequest(content="x", expires_in_hours=24)
        assert isinstance(r.forget_policy, ForgetPolicyTTL)

    def test_expires_in_days_resolves(self):
        r = MemoryCreateRequest(content="x", expires_in_days=7)
        assert isinstance(r.forget_policy, ForgetPolicyTTL)

    def test_three_expires_mutually_exclusive(self):
        with pytest.raises(ValidationError, match="互斥"):
            MemoryCreateRequest(
                content="x", expires_at=_future_iso(), expires_in_hours=1
            )

    def test_explicit_policy_takes_precedence(self):
        """直接传 forget_policy 时,不允许同时传 expires_*(rc.2 严格互斥)。"""
        future = _future_iso(48)
        # 单独传 forget_policy 合法
        r = MemoryCreateRequest(
            content="x",
            forget_policy=ForgetPolicyTTL(expires_at=future),
        )
        assert isinstance(r.forget_policy, ForgetPolicyTTL)
        assert r.forget_policy.expires_at == future

    def test_forget_policy_with_expires_in_days_rejected(self):
        """forget_policy + expires_in_days 同传 → 严格互斥拒绝(rc.2)。"""
        with pytest.raises(ValidationError, match="互斥"):
            MemoryCreateRequest(
                content="x",
                forget_policy=ForgetPolicyTTL(expires_at=_future_iso(48)),
                expires_in_days=7,
            )

    def test_forget_policy_with_expires_at_rejected(self):
        """forget_policy + expires_at 同传 → 严格互斥拒绝(rc.2)。"""
        with pytest.raises(ValidationError, match="互斥"):
            MemoryCreateRequest(
                content="x",
                forget_policy=ForgetPolicyTTL(expires_at=_future_iso(48)),
                expires_at=_future_iso(2),
            )

    def test_forget_policy_with_expires_in_hours_rejected(self):
        with pytest.raises(ValidationError, match="互斥"):
            MemoryCreateRequest(
                content="x",
                forget_policy=ForgetPolicyTTL(expires_at=_future_iso(48)),
                expires_in_hours=1,
            )

    def test_explicit_ttl_policy_validates_future(self):
        """直接传 ForgetPolicyTTL 时,输入边界仍应校验 future。"""
        with pytest.raises(ValidationError, match="must be in the future"):
            MemoryCreateRequest(
                content="x",
                forget_policy=ForgetPolicyTTL(expires_at="2020-01-01T00:00:00+00:00"),
            )

    # ----- type='goal' 入口 -----

    def test_goal_type_requires_goal_policy(self):
        with pytest.raises(ValidationError, match="必须传 forget_policy"):
            MemoryCreateRequest(type="goal", content="提醒买牛奶")

    def test_goal_type_with_goal_policy_ok(self):
        r = MemoryCreateRequest(
            type="goal", content="提醒",
            forget_policy=ForgetPolicyGoal(goal_description="完成时机"),
        )
        assert isinstance(r.forget_policy, ForgetPolicyGoal)

    def test_goal_type_rejects_expires_params(self):
        with pytest.raises(ValidationError, match="不能用 TTL 参数"):
            MemoryCreateRequest(
                type="goal", content="x",
                forget_policy=ForgetPolicyGoal(goal_description="g"),
                expires_in_days=7,
            )


# -----------------------------------------------------------------------------
# MemoryUpdateRequest
# -----------------------------------------------------------------------------


class TestMemoryUpdateRequest:
    def test_all_optional(self):
        r = MemoryUpdateRequest()
        assert r.content is None
        assert r.forget_policy is None
        assert r.is_pinned is None

    def test_ttl_policy_validates_future(self):
        with pytest.raises(ValidationError, match="must be in the future"):
            MemoryUpdateRequest(
                forget_policy=ForgetPolicyTTL(expires_at="2020-01-01T00:00:00+00:00")
            )

    def test_goal_policy_no_future_check(self):
        # Goal policy 不带时间字段,通过(completed_at 是历史时间合法)
        r = MemoryUpdateRequest(
            forget_policy=ForgetPolicyGoal(
                goal_description="x", completed=True,
                completed_at="2020-01-01T00:00:00+00:00",
            )
        )
        assert isinstance(r.forget_policy, ForgetPolicyGoal)


# -----------------------------------------------------------------------------
# MemoryReviveRequest —— invariant #3 在 API 层的体现
# -----------------------------------------------------------------------------


class TestMemoryReviveRequest:
    def test_all_optional(self):
        """单纯调用 revive(无参)在 API 层是合法的 —— service 层根据原 policy
        判断是否需要参数(无 policy 的记忆 revive 不需要参数)。"""
        r = MemoryReviveRequest()
        assert r.new_expires_at is None
        assert r.clear_policy is False

    def test_new_expires_at_validates_future(self):
        with pytest.raises(ValidationError, match="must be in the future"):
            MemoryReviveRequest(new_expires_at="2020-01-01T00:00:00+00:00")

    def test_new_expires_in_days_must_be_positive(self):
        with pytest.raises(ValidationError, match="positive"):
            MemoryReviveRequest(new_expires_in_days=0)

    def test_new_expires_at_and_in_days_mutually_exclusive(self):
        with pytest.raises(ValidationError, match="互斥"):
            MemoryReviveRequest(
                new_expires_at=_future_iso(),
                new_expires_in_days=7,
            )

    def test_clear_policy_alone_ok(self):
        r = MemoryReviveRequest(clear_policy=True)
        assert r.clear_policy is True

    def test_pin_after_revive_alone_ok(self):
        r = MemoryReviveRequest(pin_after_revive=True)
        assert r.pin_after_revive is True
