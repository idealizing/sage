"""Memory tools — thin wrappers over :class:`MemoryService`.

Sprint 1 refactor: the actual logic lives in ``memory_service.py``. These
tool factories are per-request closures that capture ``user_id`` so the
underlying service can build the namespace from a ``Principal``.

The legacy global ``_current_user_id`` ContextVar and the ``MEMORY_TOOLS``
export have been removed — the per-request factory is the only safe path
(now and after the platform transformation).

rc.2 lifecycle tools(见 plans/misty-mapping-star.md):

- ``save_memory`` 加 ``expires_at`` / ``expires_in_hours`` / ``expires_in_days`` —
  推荐 LLM 用相对时间(``expires_in_days=7`` 比手算 UTC ISO 稳)。
- ``save_goal_memory`` —— ``type='goal'``,记任务/计划/提醒;完成后调
  ``mark_memory_completed`` 立即从检索池移除;``max_age_days`` 兜底。
- ``mark_memory_completed`` —— 用户/agent 表达任务完成时调用,立即转
  forgotten + 双审计行。
- ``pin_memory`` —— 钉选记忆豁免所有自动遗忘。
- ``revive_memory`` —— 恢复已遗忘记忆;TTL 类必须传 new_expires_in_days /
  clear_policy / pin_after_revive 之一。

``delete_memory``(硬删除,不可恢复)与 ``mark_memory_completed`` /
``forget``(软标可 revive)语义不同。Agent prompt 应明确区分。
"""
import json
from typing import List, Optional

from langchain_core.tools import tool

from sage.modules.knowledge.services.principal import Principal
from sage.modules.memory._time import in_days_to_iso, in_hours_to_iso, validate_future_utc
from sage.modules.memory.memory_service import memory_service


def _resolve_ttl_iso(
    expires_at: Optional[str],
    expires_in_hours: Optional[float],
    expires_in_days: Optional[float],
) -> Optional[str]:
    """三个 expires_* 参数互斥,收敛到一个 UTC ISO 字符串。无任何参数返回 None。

    LLM 经常算错 UTC ISO,推荐用 expires_in_hours / expires_in_days(相对时间)。
    """
    provided = [p for p in (expires_at, expires_in_hours, expires_in_days) if p is not None]
    if not provided:
        return None
    if len(provided) > 1:
        raise ValueError("expires_at / expires_in_hours / expires_in_days 互斥,只能传一个")
    if expires_at is not None:
        return validate_future_utc(expires_at)
    if expires_in_hours is not None:
        return in_hours_to_iso(expires_in_hours)
    return in_days_to_iso(expires_in_days)


def create_memory_tools(user_id: str) -> list:
    """Build memory tools bound to ``user_id`` for a single chat request.

    Lifecycle: ONE call per request. Do not share across requests.
    """
    principal = Principal.user(user_id, source="chat")
    svc = memory_service

    @tool
    async def save_memory(
        content: str,
        memory_type: str = "fact",
        confidence: float = 0.8,
        expires_at: Optional[str] = None,
        expires_in_hours: Optional[float] = None,
        expires_in_days: Optional[float] = None,
    ) -> str:
        """保存一条记忆到用户的全局记忆库。

        当用户表达偏好、重要事实、计划时调用此工具。

        临时性记忆(本周/本月有效)用 ``expires_in_days`` 或 ``expires_in_hours``
        设置自动遗忘 —— 比传 UTC ISO 时间稳。永久记忆三个 expires 参数都不传。

        Args:
            content: 记忆内容(如"用户喜欢Python编程")
            memory_type: entity / preference / fact / event(默认 fact)。
                任务/计划类用 ``save_goal_memory``,不要用这个。
            confidence: 置信度 0.0-1.0
            expires_at: ISO 8601 带时区(如 "2026-12-31T23:59:00+00:00"),必须未来
            expires_in_hours: 相对小时(>0)
            expires_in_days: 相对天数(>0)。三个 expires 参数互斥。

        Returns:
            记忆的 key
        """
        try:
            iso = _resolve_ttl_iso(expires_at, expires_in_hours, expires_in_days)
            forget_policy = {"kind": "ttl", "expires_at": iso} if iso else None
            key = await svc.save(
                content,
                principal=principal,
                memory_type=memory_type,
                confidence=confidence,
                forget_policy=forget_policy,
            )
            return f"记忆已保存: {key}"
        except Exception as e:
            return f"保存记忆失败: {str(e)}"

    @tool
    async def save_goal_memory(
        content: str,
        goal_description: str,
        max_age_days: int = 90,
    ) -> str:
        """保存目标型记忆(``type='goal'``)。用于任务/计划/提醒类。

        ``goal_description`` 描述"什么算完成";用户/agent 表达完成时调用
        ``mark_memory_completed(key)`` 立即从检索池移除。

        ``max_age_days`` 是兜底:若超过此天数仍未完成,自动遗忘(默认 90)。

        Args:
            content: 记忆内容(如"提醒用户买牛奶")
            goal_description: 完成条件(如"用户已购买牛奶")
            max_age_days: 兜底超时天数(>=1,默认 90)

        Returns:
            记忆的 key(用户完成任务时,记得调 mark_memory_completed(key))
        """
        try:
            forget_policy = {
                "kind": "goal",
                "goal_description": goal_description,
                "completed": False,
                "completed_at": None,
                "max_age_days": max_age_days,
            }
            key = await svc.save(
                content,
                principal=principal,
                memory_type="goal",
                forget_policy=forget_policy,
            )
            return f"目标记忆已保存: {key}(完成时调 mark_memory_completed)"
        except Exception as e:
            return f"保存目标记忆失败: {str(e)}"

    @tool
    async def mark_memory_completed(key: str) -> str:
        """标记目标记忆已完成。立即从检索池移除(可通过 revive_memory 恢复)。

        在用户消息表明任务已完成时调用。仅对 ``type='goal'`` 记忆有效。

        Args:
            key: 由 save_goal_memory 返回的记忆 key

        Returns:
            操作结果
        """
        try:
            result = await svc.mark_goal_completed(key, principal=principal)
            if result is None:
                return f"记忆 {key} 不存在"
            return f"目标记忆 {key} 已标记完成并移出检索池"
        except ValueError as e:
            return f"标记失败: {str(e)}"
        except Exception as e:
            return f"标记失败: {str(e)}"

    @tool
    async def pin_memory(key: str) -> str:
        """钉选记忆,豁免所有自动遗忘条件(TTL / goal max_age 等)。

        Args:
            key: 记忆的 key

        Returns:
            操作结果
        """
        try:
            result = await svc.set_pinned(key, principal=principal, pinned=True)
            if result is None:
                return f"记忆 {key} 不存在"
            return f"记忆 {key} 已钉选"
        except Exception as e:
            return f"钉选失败: {str(e)}"

    @tool
    async def revive_memory(
        key: str,
        new_expires_in_days: Optional[float] = None,
        new_expires_at: Optional[str] = None,
        clear_policy: bool = False,
        pin_after_revive: bool = False,
    ) -> str:
        """恢复一条已遗忘的记忆。

        对 TTL 类记忆,必须传以下任一(否则记忆 revive 后下次读会立刻又遗忘):
        - ``new_expires_in_days``(推荐)/ ``new_expires_at``:设新过期时间
        - ``clear_policy=True``:清空 policy 变永久记忆
        - ``pin_after_revive=True``:钉选(隐含 clear_policy)

        对 goal 类记忆,自动清 completed 标记 + 刷新 created_at(max_age 重新计时)。

        Args:
            key: 记忆的 key
            new_expires_in_days: 相对天数(优先,易让 LLM 用对)
            new_expires_at: ISO 8601 带时区,必须未来,与 new_expires_in_days 互斥
            clear_policy: 清空 forget_policy
            pin_after_revive: 钉选

        Returns:
            操作结果
        """
        try:
            result = await svc.revive(
                key,
                principal=principal,
                new_expires_at=new_expires_at,
                new_expires_in_days=new_expires_in_days,
                clear_policy=clear_policy,
                pin_after_revive=pin_after_revive,
            )
            if result is None:
                return f"记忆 {key} 不存在"
            return f"记忆 {key} 已恢复"
        except ValueError as e:
            return f"恢复失败: {str(e)}"
        except Exception as e:
            return f"恢复失败: {str(e)}"

    @tool
    async def search_memory(query: str, limit: int = 5) -> str:
        """搜索用户的全局记忆库中与查询相关的 active 记忆。

        使用语义相似度检索(如果已配置 pgvector),否则使用关键词匹配。
        已遗忘的记忆不会出现在结果中(rc.2 invariant #1)。

        Args:
            query: 搜索查询(如"用户喜欢什么编程语言")
            limit: 返回数量限制

        Returns:
            匹配的记忆列表(JSON 格式)
        """
        try:
            records = await svc.search(query, principal=principal, limit=limit)
            if not records:
                return "未找到相关记忆"
            return json.dumps(
                [
                    {
                        "key": r.key,
                        "content": r.content,
                        "type": r.type,
                        "confidence": r.confidence,
                        "created_at": r.created_at,
                    }
                    for r in records
                ],
                ensure_ascii=False,
                indent=2,
            )
        except Exception as e:
            return f"搜索记忆失败: {str(e)}"

    @tool
    async def list_memories(memory_type: Optional[str] = None) -> str:
        """列出用户所有 active 记忆。

        Args:
            memory_type: 可选,按类型筛选 (entity/preference/fact/event/goal)

        Returns:
            记忆列表(JSON 格式)
        """
        try:
            records = await svc.list(principal=principal, memory_type=memory_type)
            if not records:
                return "当前没有保存的记忆"
            return json.dumps(
                [
                    {
                        "key": r.key,
                        "content": r.content,
                        "type": r.type,
                        "confidence": r.confidence,
                        "created_at": r.created_at,
                    }
                    for r in records
                ],
                ensure_ascii=False,
                indent=2,
            )
        except Exception as e:
            return f"获取记忆列表失败: {str(e)}"

    @tool
    async def delete_memory(key: str) -> str:
        """**永久删除**一条记忆(不可恢复)。

        与 mark_memory_completed / forget(可 revive)语义不同。仅在用户
        明确说"永久删除"或"彻底清除"时调用。"暂时不需要"/"忘记"应该用
        mark_memory_completed(目标记忆)或先用 search_memory 找到 key 再
        引导用户决定。

        Args:
            key: 记忆的 key(由 save_memory 返回)

        Returns:
            操作结果
        """
        try:
            await svc.delete(key, principal=principal)
            return f"记忆 {key} 已永久删除"
        except Exception as e:
            return f"删除记忆失败: {str(e)}"

    return [
        save_memory,
        save_goal_memory,
        mark_memory_completed,
        pin_memory,
        revive_memory,
        search_memory,
        list_memories,
        delete_memory,
    ]
