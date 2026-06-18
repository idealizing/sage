"""Migrate ``memories.user.default`` rows to a real per-user prefix.

History: before per-user namespacing landed, all chat memories were written
under the placeholder prefix ``memories.user.default``. After the rc.2
namespace correction, each user's memory lives under
``memories.user.<user_id>``, and the legacy ``default`` prefix is orphaned
data that no business path reads.

This script is a **manual, one-shot** migration tool. It does NOT run at
boot, and there is no runtime dual-read fallback (which would risk leaking
one user's memory into another's namespace).

Usage:

    # Dry run — print counts, no writes
    backend/.venv/bin/python backend/scripts/migrate_memory_default_prefix.py \
        --user-id 968af5e6-c716-447a-b56e-9f9354b2d816 --dry-run

    # Real migration
    backend/.venv/bin/python backend/scripts/migrate_memory_default_prefix.py \
        --user-id 968af5e6-c716-447a-b56e-9f9354b2d816

Behaviour:
- Updates ``store`` rows where ``prefix='memories.user.default'`` to
  ``memories.user.<target_user_id>``, in a single transaction.
- Updates ``store_vectors`` rows likewise.
- If a key already exists under the target prefix, **skip** that row
  (in both tables) and report it. The legacy default row stays where it is
  so the operator can decide manually (delete the dup / inspect / merge).
- Conflict checks run BEFORE the UPDATE, so a partial run cannot leave
  the kv and vector tables out of sync.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

logger = logging.getLogger("migrate_memory_default_prefix")


SOURCE_PREFIX = "memories.user.default"


def _target_prefix(user_id: str) -> str:
    return f"memories.user.{user_id}"


async def _conflict_keys(conn, source_prefix: str, target_prefix: str) -> set[str]:
    """Return store keys present in BOTH source and target prefix.

    These rows must be skipped during UPDATE — otherwise we'd violate the
    ``(prefix, key)`` primary key on ``store`` or
    ``(prefix, key, field_name)`` on ``store_vectors``.
    """
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT s.key
            FROM store s
            INNER JOIN store t ON t.prefix = %s AND t.key = s.key
            WHERE s.prefix = %s
            """,
            (target_prefix, source_prefix),
        )
        return {row[0] for row in await cur.fetchall()}


async def _count_rows(conn, table: str, prefix: str) -> int:
    async with conn.cursor() as cur:
        await cur.execute(
            f"SELECT count(*) FROM {table} WHERE prefix = %s", (prefix,)
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0


async def _migrate(user_id: str, *, dry_run: bool) -> int:
    """Returns the process exit code: 0 success, 2 conflicts, 1 unexpected error.

    DB-level constraint:``store_vectors.(prefix, key)`` 是 FOREIGN KEY
    引用 ``store.(prefix, key)``,且**不可 deferrable**,只配
    ``ON DELETE CASCADE``。所以无法直接 ``UPDATE store SET prefix=...``
    (会立刻撞 FK,因为 store_vectors 仍指向旧 prefix)。

    采用 **INSERT-then-DELETE** 模式:
      1. ``INSERT INTO store ... SELECT FROM store WHERE prefix=default``
         (新 prefix 的 store 行先就位)
      2. ``INSERT INTO store_vectors ... SELECT FROM store_vectors WHERE prefix=default``
         (此时 FK 指向已存在的新 store 行,合法)
      3. ``DELETE FROM store WHERE prefix=default``
         (``ON DELETE CASCADE`` 自动清掉剩余的 default store_vectors 行)

    冲突处理:目标 prefix 已有同 key 时,``ON CONFLICT DO NOTHING``
    跳过;最后再统计这种冲突 key 让 operator 决定如何处理(脚本不删
    源数据,只跳过不动)。
    """
    # Lazy import — these read settings/env so importing at module top would
    # fail in environments without backend dependencies (e.g. CI doctest).
    from sage.core.database import pool

    target = _target_prefix(user_id)

    await pool.open()
    try:
        async with pool.connection() as conn:
            async with conn.transaction():
                store_count = await _count_rows(conn, "store", SOURCE_PREFIX)
                vector_count = await _count_rows(conn, "store_vectors", SOURCE_PREFIX)
                conflicts = await _conflict_keys(conn, SOURCE_PREFIX, target)

                logger.info("source prefix:        %s", SOURCE_PREFIX)
                logger.info("target prefix:        %s", target)
                logger.info("store rows to move:   %d", store_count)
                logger.info("vector rows to move:  %d", vector_count)
                logger.info("conflict keys (skip): %d", len(conflicts))
                if conflicts:
                    sample = sorted(conflicts)[:10]
                    logger.warning(
                        "first %d conflicts: %s%s",
                        len(sample), sample,
                        " ... (truncated)" if len(conflicts) > 10 else "",
                    )

                if dry_run:
                    logger.info("dry-run: no writes")
                    return 0

                if store_count == 0 and vector_count == 0:
                    logger.info("nothing to migrate")
                    return 0

                async with conn.cursor() as cur:
                    # Step 1: copy store rows to target prefix.
                    # Conflicts (target already has this key) are skipped.
                    await cur.execute(
                        """
                        INSERT INTO store (prefix, key, value, created_at, updated_at, expires_at, ttl_minutes)
                        SELECT %s, key, value, created_at, updated_at, expires_at, ttl_minutes
                        FROM store
                        WHERE prefix = %s
                        ON CONFLICT (prefix, key) DO NOTHING
                        """,
                        (target, SOURCE_PREFIX),
                    )
                    inserted_store = cur.rowcount

                    # Step 2: copy store_vectors rows.  FK is satisfied
                    # because the matching (target, key) rows in `store`
                    # were just inserted in step 1.  Conflict skip avoids
                    # PK violation when target already has the vector row.
                    await cur.execute(
                        """
                        INSERT INTO store_vectors (prefix, key, field_name, embedding, created_at, updated_at)
                        SELECT %s, key, field_name, embedding, created_at, updated_at
                        FROM store_vectors
                        WHERE prefix = %s
                        ON CONFLICT (prefix, key, field_name) DO NOTHING
                        """,
                        (target, SOURCE_PREFIX),
                    )
                    inserted_vectors = cur.rowcount

                    # Step 3: delete the source rows.  We delete only those
                    # NOT in the conflict set — conflicts are left in place
                    # so the operator can inspect/decide manually.  CASCADE
                    # cleans up the matching store_vectors rows.
                    if conflicts:
                        await cur.execute(
                            "DELETE FROM store "
                            "WHERE prefix = %s AND key <> ALL(%s)",
                            (SOURCE_PREFIX, list(conflicts)),
                        )
                    else:
                        await cur.execute(
                            "DELETE FROM store WHERE prefix = %s",
                            (SOURCE_PREFIX,),
                        )
                    deleted_store = cur.rowcount

                logger.info(
                    "migrated: inserted store=%d vectors=%d; deleted source store=%d (CASCADE handles vectors); skipped(conflict)=%d",
                    inserted_store, inserted_vectors, deleted_store, len(conflicts),
                )
                return 0 if not conflicts else 2
    finally:
        await pool.close()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    parser = argparse.ArgumentParser(
        description="Migrate memories.user.default rows to memories.user.<user-id>"
    )
    parser.add_argument(
        "--user-id", required=True,
        help="Target user UUID. Memories under memories.user.default move to memories.user.<user-id>.",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print counts only;不写库。",
    )
    args = parser.parse_args()

    if not args.user_id.strip():
        parser.error("--user-id must be non-empty")

    return asyncio.run(_migrate(args.user_id.strip(), dry_run=args.dry_run))


if __name__ == "__main__":
    sys.exit(main())
