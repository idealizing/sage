"""Unit tests for memory._time and memory.forget_engine.

These two modules are pure-function infra for the lifecycle state machine.
The tests focus on:
- Backward compatibility:naive ISO strings (老数据) parse without raising
- Input boundary:future-time validation rejects naive / past
- evaluate_forget_reason 全分支(TTL, goal completed, goal max_age, pinned,
  no policy)和 assert 防御(non-active 调用)
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from sage.modules.memory import _time as t
from sage.modules.memory.forget_engine import evaluate_forget_reason, is_active


# -----------------------------------------------------------------------------
# _time.py
# -----------------------------------------------------------------------------


class TestUtcNowIso:
    def test_returns_string_with_timezone(self):
        s = t.utc_now_iso()
        assert isinstance(s, str)
        # 必须能被 fromisoformat 解析,且带时区
        dt = datetime.fromisoformat(s)
        assert dt.tzinfo is not None


class TestParseIsoUtc:
    def test_parses_aware_iso(self):
        s = "2026-06-17T10:00:00+00:00"
        dt = t.parse_iso_utc(s)
        assert dt.tzinfo is not None
        assert dt == datetime(2026, 6, 17, 10, 0, 0, tzinfo=timezone.utc)

    def test_parses_aware_iso_with_offset(self):
        s = "2026-06-17T18:00:00+08:00"
        dt = t.parse_iso_utc(s)
        # 转 UTC 后是 10:00
        assert dt.astimezone(timezone.utc) == datetime(
            2026, 6, 17, 10, 0, 0, tzinfo=timezone.utc
        )

    def test_naive_iso_treated_as_utc(self):
        """老数据兼容:datetime.now().isoformat() 写出来是 naive,
        parse_iso_utc 必须按 UTC 兜底,不能抛。"""
        s = "2026-01-01T00:00:00"
        dt = t.parse_iso_utc(s)
        assert dt.tzinfo is timezone.utc
        assert dt == datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)


class TestValidateFutureUtc:
    def test_rejects_naive(self):
        with pytest.raises(ValueError, match="must include timezone"):
            t.validate_future_utc("2030-01-01T00:00:00")

    def test_rejects_past(self):
        with pytest.raises(ValueError, match="must be in the future"):
            t.validate_future_utc("2020-01-01T00:00:00+00:00")

    def test_rejects_unparseable(self):
        with pytest.raises(ValueError, match="not a valid ISO datetime"):
            t.validate_future_utc("not-a-time")

    def test_accepts_future_aware(self):
        future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        result = t.validate_future_utc(future)
        # 输出应该是规范化的 UTC ISO
        dt = datetime.fromisoformat(result)
        assert dt.tzinfo is not None
        assert dt > datetime.now(timezone.utc)


class TestRelativeTime:
    def test_in_hours_to_iso_future(self):
        before = datetime.now(timezone.utc)
        s = t.in_hours_to_iso(2)
        after = datetime.now(timezone.utc)
        dt = datetime.fromisoformat(s)
        assert dt.tzinfo is not None
        delta = dt - before
        # 应该在 [2h, 2h + 处理时间] 内
        assert timedelta(hours=2) <= delta <= timedelta(hours=2) + (after - before) + timedelta(seconds=1)

    def test_in_hours_rejects_zero_or_negative(self):
        with pytest.raises(ValueError, match="positive"):
            t.in_hours_to_iso(0)
        with pytest.raises(ValueError, match="positive"):
            t.in_hours_to_iso(-1)

    def test_in_days_to_iso_future(self):
        s = t.in_days_to_iso(7)
        dt = datetime.fromisoformat(s)
        delta = dt - datetime.now(timezone.utc)
        assert timedelta(days=6, hours=23) <= delta <= timedelta(days=7, seconds=1)


# -----------------------------------------------------------------------------
# forget_engine.py — is_active
# -----------------------------------------------------------------------------


class TestIsActive:
    def test_missing_lifecycle_treated_as_active(self):
        """老数据兼容:升级前的记忆没有 lifecycle 字段,默认按 active。"""
        assert is_active({"content": "x"}) is True

    def test_explicit_active(self):
        assert is_active({"lifecycle": "active"}) is True

    def test_forgotten(self):
        assert is_active({"lifecycle": "forgotten"}) is False

    def test_unknown_value(self):
        # 异常状态字符串不是 active —— 防御性,不应在生产出现
        assert is_active({"lifecycle": "weird-state"}) is False


# -----------------------------------------------------------------------------
# forget_engine.py — evaluate_forget_reason
# -----------------------------------------------------------------------------


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 6, 17, 12, 0, 0, tzinfo=timezone.utc)


class TestEvaluateForgetReason:
    def test_no_policy_returns_none(self, now):
        v = {"lifecycle": "active", "content": "x"}
        assert evaluate_forget_reason(v, now) is None

    def test_pinned_overrides_all(self, now):
        v = {
            "lifecycle": "active",
            "is_pinned": True,
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
        }
        # 已经过期的 TTL,但 pin 豁免
        assert evaluate_forget_reason(v, now) is None

    def test_assert_on_non_active(self, now):
        """契约:调用方必须先 is_active 检查。"""
        v = {"lifecycle": "forgotten"}
        with pytest.raises(AssertionError):
            evaluate_forget_reason(v, now)

    # ----- TTL -----

    def test_ttl_in_future_returns_none(self, now):
        v = {
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": "2030-01-01T00:00:00+00:00"},
        }
        assert evaluate_forget_reason(v, now) is None

    def test_ttl_in_past_returns_ttl_expired(self, now):
        v = {
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00+00:00"},
        }
        assert evaluate_forget_reason(v, now) == "ttl_expired"

    def test_ttl_at_exact_now_expires(self, now):
        """边界:expires_at == now,按 <= 比较,应该过期。"""
        v = {
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": now.isoformat()},
        }
        assert evaluate_forget_reason(v, now) == "ttl_expired"

    def test_ttl_naive_expires_at(self, now):
        """老数据兼容:naive expires_at 按 UTC 解析。"""
        v = {
            "lifecycle": "active",
            "forget_policy": {"kind": "ttl", "expires_at": "2020-01-01T00:00:00"},
        }
        assert evaluate_forget_reason(v, now) == "ttl_expired"

    # ----- Goal -----

    def test_goal_not_completed_within_max_age(self, now):
        v = {
            "lifecycle": "active",
            "created_at": "2026-06-15T00:00:00+00:00",  # 2 天前
            "forget_policy": {
                "kind": "goal",
                "goal_description": "buy milk",
                "completed": False,
                "max_age_days": 90,
            },
        }
        assert evaluate_forget_reason(v, now) is None

    def test_goal_completed_returns_goal_completed(self, now):
        v = {
            "lifecycle": "active",
            "created_at": "2026-06-15T00:00:00+00:00",
            "forget_policy": {
                "kind": "goal",
                "goal_description": "buy milk",
                "completed": True,
                "completed_at": "2026-06-16T00:00:00+00:00",
                "max_age_days": 90,
            },
        }
        assert evaluate_forget_reason(v, now) == "goal_completed"

    def test_goal_max_age_exceeded(self, now):
        v = {
            "lifecycle": "active",
            "created_at": "2026-01-01T00:00:00+00:00",  # 168 天前
            "forget_policy": {
                "kind": "goal",
                "goal_description": "long-running",
                "completed": False,
                "max_age_days": 90,
            },
        }
        assert evaluate_forget_reason(v, now) == "goal_max_age"

    def test_goal_no_created_at_no_max_age_check(self, now):
        """缺 created_at 时不能算 max_age,只看 completed 状态。"""
        v = {
            "lifecycle": "active",
            # 故意不设 created_at
            "forget_policy": {
                "kind": "goal",
                "goal_description": "x",
                "completed": False,
                "max_age_days": 90,
            },
        }
        assert evaluate_forget_reason(v, now) is None

    def test_goal_completed_takes_precedence_over_max_age(self, now):
        """两个条件同时满足时,completed 优先 —— reason 决定后续审计 + 前端展示。"""
        v = {
            "lifecycle": "active",
            "created_at": "2026-01-01T00:00:00+00:00",  # 超过 max_age
            "forget_policy": {
                "kind": "goal",
                "goal_description": "x",
                "completed": True,
                "max_age_days": 90,
            },
        }
        assert evaluate_forget_reason(v, now) == "goal_completed"

    # ----- 未识别的 kind 不应该崩 -----

    def test_unknown_policy_kind_returns_none(self, now):
        """前向兼容:未来加 counter/decay 等新 kind,旧版本读到时不应 transition。"""
        v = {
            "lifecycle": "active",
            "forget_policy": {"kind": "counter", "remaining_uses": 0},
        }
        assert evaluate_forget_reason(v, now) is None
