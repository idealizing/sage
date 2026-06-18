"""Unit tests for the manual default-prefix migration script.

Verifies the conflict-detection branches and dry-run safety. We mock
``pool.connection()`` so the test runs without a live database — the
script's value is its SQL/branch logic, which we exercise here without
needing real data.
"""
from __future__ import annotations

import importlib.util
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# 脚本不是 package,直接按文件路径 load 一次,缓存到模块名 ``mig``。
_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "migrate_memory_default_prefix.py"
_spec = importlib.util.spec_from_file_location("migrate_memory_default_prefix", _SCRIPT)
_mig = importlib.util.module_from_spec(_spec)
sys.modules["migrate_memory_default_prefix"] = _mig
_spec.loader.exec_module(_mig)
mig = _mig  # alias for tests below


def _make_conn(
    counts: tuple[int, int],
    conflict_keys: list[str],
    *,
    rowcount: int = 5,
):
    """Build an AsyncMock conn whose ``execute``/``fetch*`` follow script call order.

    The script issues:
      1. SELECT count → fetchone   (store count)
      2. SELECT count → fetchone   (vector count)
      3. SELECT JOIN  → fetchall   (conflict keys)
      4. UPDATE store              (rowcount only)
      5. UPDATE store_vectors      (rowcount only)
    """
    cursor = AsyncMock()
    cursor.rowcount = rowcount

    cursor.execute = AsyncMock(return_value=None)
    # fetchone called twice (store count, vector count); fetchall called once.
    cursor.fetchone = AsyncMock(side_effect=[(counts[0],), (counts[1],)])
    cursor.fetchall = AsyncMock(return_value=[(k,) for k in conflict_keys])

    @asynccontextmanager
    async def _cursor_ctx():
        yield cursor

    conn = MagicMock()
    conn.cursor = _cursor_ctx

    @asynccontextmanager
    async def _txn():
        yield None

    conn.transaction = _txn
    return conn, cursor


@asynccontextmanager
async def _conn_ctx(conn):
    yield conn


def _patched_pool(conn):
    pool_mock = MagicMock()
    pool_mock.open = AsyncMock()
    pool_mock.close = AsyncMock()
    pool_mock.connection = MagicMock(return_value=_conn_ctx(conn))
    return pool_mock


class TestMigrateDryRun:
    @pytest.mark.asyncio
    async def test_dry_run_no_writes(self):
        # mig already loaded at module top

        conn, cursor = _make_conn(counts=(5, 5), conflict_keys=[])
        pool_mock = _patched_pool(conn)
        with patch.object(mig, "pool", pool_mock, create=True), \
             patch("sage.core.database.pool", pool_mock):
            rc = await mig._migrate("u-1", dry_run=True)
        assert rc == 0
        # 三次 SELECT(2 个 count + 1 个 conflict);UPDATE 必须 0 次。
        executed = [c.args[0] for c in cursor.execute.await_args_list]
        select_count = sum(1 for s in executed if s.lstrip().upper().startswith("SELECT"))
        update_count = sum(1 for s in executed if s.lstrip().upper().startswith("UPDATE"))
        assert select_count >= 3
        assert update_count == 0


class TestMigrateConflicts:
    @pytest.mark.asyncio
    async def test_conflict_uses_array_filter_on_delete(self):
        """有冲突时,源数据 DELETE 必须带 ``key <> ALL(%s)`` 排除冲突 key,
        让 operator 手动处理冲突;INSERT 用 ``ON CONFLICT DO NOTHING`` 跳过。"""
        # mig already loaded at module top

        conn, cursor = _make_conn(counts=(10, 10), conflict_keys=["k-conflict"])
        pool_mock = _patched_pool(conn)
        with patch.object(mig, "pool", pool_mock, create=True), \
             patch("sage.core.database.pool", pool_mock):
            rc = await mig._migrate("u-1", dry_run=False)
        # 返回 2 表示有冲突跳过(see _migrate docstring)
        assert rc == 2

        executed = [c.args for c in cursor.execute.await_args_list]
        # 两条 INSERT(store + store_vectors)都必须用 ON CONFLICT DO NOTHING
        insert_sqls = [
            (sql, params) for sql, params in executed
            if sql.lstrip().upper().startswith("INSERT")
        ]
        assert len(insert_sqls) == 2
        for sql, _ in insert_sqls:
            assert "ON CONFLICT" in sql
            assert "DO NOTHING" in sql

        # 一条 DELETE(只删 store —— store_vectors 由 ON DELETE CASCADE 联动)
        # 必须带 key <> ALL,保留冲突源行让 operator 手动处理
        delete_sqls = [
            (sql, params) for sql, params in executed
            if sql.lstrip().upper().startswith("DELETE")
        ]
        assert len(delete_sqls) == 1
        sql, params = delete_sqls[0]
        assert "key <> ALL(%s)" in sql
        assert isinstance(params[-1], list) and params[-1] == ["k-conflict"]

    @pytest.mark.asyncio
    async def test_no_conflicts_uses_simple_delete(self):
        """无冲突时,DELETE 没有 ALL filter,简单按 prefix 删全部。"""
        # mig already loaded at module top

        conn, cursor = _make_conn(counts=(10, 10), conflict_keys=[])
        pool_mock = _patched_pool(conn)
        with patch.object(mig, "pool", pool_mock, create=True), \
             patch("sage.core.database.pool", pool_mock):
            rc = await mig._migrate("u-1", dry_run=False)
        assert rc == 0

        delete_sqls = [
            c.args[0] for c in cursor.execute.await_args_list
            if c.args[0].lstrip().upper().startswith("DELETE")
        ]
        assert len(delete_sqls) == 1
        # 简单 DELETE,无 ALL filter
        assert "ALL" not in delete_sqls[0]

    @pytest.mark.asyncio
    async def test_empty_source_no_writes(self):
        """source prefix 没数据时(已迁移过)不调 UPDATE,返回 0。"""
        # mig already loaded at module top

        conn, cursor = _make_conn(counts=(0, 0), conflict_keys=[])
        pool_mock = _patched_pool(conn)
        with patch.object(mig, "pool", pool_mock, create=True), \
             patch("sage.core.database.pool", pool_mock):
            rc = await mig._migrate("u-1", dry_run=False)
        assert rc == 0
        update_sqls = [
            c.args[0] for c in cursor.execute.await_args_list
            if c.args[0].lstrip().upper().startswith("UPDATE")
        ]
        assert len(update_sqls) == 0


class TestTargetPrefixHelper:
    def test_target_prefix_format(self):
        # mig already loaded at module top

        assert mig._target_prefix("abc") == "memories.user.abc"
        assert mig.SOURCE_PREFIX == "memories.user.default"
