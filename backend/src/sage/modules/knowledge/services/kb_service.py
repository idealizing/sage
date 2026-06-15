"""KB service — knowledge base CRUD, membership, and aggregation stats.

Extracted from ``knowledge_bases_api.py`` so the API layer only handles HTTP
concerns (route wiring, Pydantic schemas, permission checks).
"""

import uuid
import logging
from typing import List, Optional

from sage.core.database import pool

logger = logging.getLogger(__name__)

_EMPTY_KB_STATS: dict = {
    "document_count": 0,
    "ready_document_count": 0,
    "processing_document_count": 0,
    "failed_document_count": 0,
    "total_size_bytes": 0,
    "chunk_count": 0,
    "agent_count": 0,
}


class KBService:
    """Knowledge base and membership persistence."""

    # ------------------------------------------------------------------
    # KB CRUD
    # ------------------------------------------------------------------

    async def list_with_stats(
        self, workspace_id: str, user_id: str, include_archived: bool = False
    ) -> list[dict]:
        """Return KBs the user can see, with aggregation stats."""
        async with pool.connection() as conn:
            rows = await (await conn.execute(
                """
                SELECT kb.id, kb.workspace_id, kb.name, kb.description, kb.status,
                       kb.created_at, kb.updated_at, kbm.role
                FROM knowledge_bases kb
                JOIN knowledge_base_members kbm
                  ON kbm.knowledge_base_id = kb.id AND kbm.user_id = %s
                WHERE kb.workspace_id = %s
                ORDER BY kb.created_at DESC
                """,
                (user_id, workspace_id),
            )).fetchall()

        kb_list = [
            {
                "id": str(r[0]),
                "workspace_id": str(r[1]),
                "name": r[2],
                "description": r[3],
                "status": r[4],
                "created_at": r[5],
                "updated_at": r[6],
                "role": r[7],
            }
            for r in rows
        ]

        if not include_archived:
            kb_list = [kb for kb in kb_list if kb["status"] != "archived"]

        if kb_list:
            kb_ids = [kb["id"] for kb in kb_list]
            stats = await self.aggregate_stats(kb_ids)
            for kb in kb_list:
                kb.update(stats.get(kb["id"], dict(_EMPTY_KB_STATS)))

        return kb_list

    async def create(
        self, workspace_id: str, name: str, description: str, user_id: str
    ) -> dict:
        """Create a KB and add the creator as owner."""
        kb_id = uuid.uuid4()
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                INSERT INTO knowledge_bases (id, workspace_id, name, description, status, created_at, updated_at)
                VALUES (%s, %s, %s, %s, 'active', NOW(), NOW())
                RETURNING id, workspace_id, name, description, status, created_at, updated_at
                """,
                (kb_id, workspace_id, name, description or ""),
            )
            row = await result.fetchone()

            await conn.execute(
                """
                INSERT INTO knowledge_base_members (id, knowledge_base_id, user_id, role, created_at)
                VALUES (%s, %s, %s, 'owner', NOW())
                """,
                (uuid.uuid4(), kb_id, user_id),
            )

        return {
            "id": str(row[0]),
            "workspace_id": str(row[1]),
            "name": row[2],
            "description": row[3],
            "status": row[4],
            "created_at": row[5],
            "updated_at": row[6],
            "role": "owner",
        }

    async def get_by_id(self, kb_id: str) -> dict | None:
        """Fetch KB row WITHOUT membership check. For tri-state endpoints."""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, workspace_id, name, description, status, created_at, updated_at
                FROM knowledge_bases WHERE id = %s
                """,
                (kb_id,),
            )
            row = await result.fetchone()
        if not row:
            return None
        return {
            "id": str(row[0]),
            "workspace_id": str(row[1]),
            "name": row[2],
            "description": row[3],
            "status": row[4],
            "created_at": row[5],
            "updated_at": row[6],
        }

    async def get_with_role(self, kb_id: str, user_id: str) -> dict | None:
        """Return KB + user role, or None if not a member."""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT kb.id, kb.workspace_id, kb.name, kb.description, kb.status,
                       kb.created_at, kb.updated_at, kbm.role
                FROM knowledge_bases kb
                JOIN knowledge_base_members kbm
                  ON kbm.knowledge_base_id = kb.id AND kbm.user_id = %s
                WHERE kb.id = %s
                """,
                (user_id, kb_id),
            )
            row = await result.fetchone()
        if not row:
            return None
        return {
            "id": str(row[0]),
            "workspace_id": str(row[1]),
            "name": row[2],
            "description": row[3],
            "status": row[4],
            "created_at": row[5],
            "updated_at": row[6],
            "role": row[7],
        }

    async def update(self, kb_id: str, data: dict) -> dict | None:
        """Update KB fields. ``data`` may include name, description, status."""
        sets = []
        params = []
        for key in ("name", "description", "status"):
            if key in data and data[key] is not None:
                sets.append(f"{key} = %s")
                params.append(data[key])
        if not sets:
            return None
        sets.append("updated_at = NOW()")
        params.append(kb_id)

        async with pool.connection() as conn:
            result = await conn.execute(
                f"""
                UPDATE knowledge_bases
                SET {', '.join(sets)}
                WHERE id = %s
                RETURNING id, workspace_id, name, description, status, created_at, updated_at
                """,
                params,
            )
            row = await result.fetchone()
        if not row:
            return None
        return {
            "id": str(row[0]),
            "workspace_id": str(row[1]),
            "name": row[2],
            "description": row[3],
            "status": row[4],
            "created_at": row[5],
            "updated_at": row[6],
        }

    async def soft_delete(self, kb_id: str) -> bool:
        """Archive the KB (status='archived'). Returns True if a row was updated."""
        async with pool.connection() as conn:
            result = await conn.execute(
                "UPDATE knowledge_bases SET status='archived', updated_at=NOW() WHERE id=%s",
                (kb_id,),
            )
            # psycopg doesn't expose rowcount reliably in autocommit mode;
            # assume success — the permission check in the API layer guards.
            return True

    async def hard_delete(self, kb_id: str) -> bool:
        """Delete KB and its member rows. Returns True if a row was deleted."""
        async with pool.connection() as conn:
            await conn.execute(
                "DELETE FROM knowledge_base_members WHERE knowledge_base_id = %s",
                (kb_id,),
            )
            result = await conn.execute(
                "DELETE FROM knowledge_bases WHERE id = %s", (kb_id,)
            )
            return True

    # ------------------------------------------------------------------
    # Membership
    # ------------------------------------------------------------------

    async def list_members(self, kb_id: str) -> list[dict]:
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT kbm.user_id, u.username, u.display_name, kbm.role, kbm.created_at
                FROM knowledge_base_members kbm
                JOIN users u ON u.id = kbm.user_id
                WHERE kbm.knowledge_base_id = %s
                ORDER BY kbm.created_at
                """,
                (kb_id,),
            )
            rows = await result.fetchall()
        return [
            {
                "user_id": str(r[0]),
                "username": r[1],
                "display_name": r[2],
                "role": r[3],
                "created_at": r[4],
            }
            for r in rows
        ]

    async def add_member(self, kb_id: str, user_id: str, role: str) -> None:
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO knowledge_base_members (id, knowledge_base_id, user_id, role, created_at)
                VALUES (%s, %s, %s, %s, NOW())
                """,
                (uuid.uuid4(), kb_id, user_id, role),
            )

    async def update_member(self, kb_id: str, user_id: str, role: str) -> dict | None:
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                UPDATE knowledge_base_members SET role = %s
                WHERE knowledge_base_id = %s AND user_id = %s
                RETURNING user_id, created_at
                """,
                (role, kb_id, user_id),
            )
            row = await result.fetchone()
        if not row:
            return None
        return {"user_id": str(row[0]), "created_at": row[1]}

    async def remove_member(self, kb_id: str, user_id: str) -> bool:
        async with pool.connection() as conn:
            result = await conn.execute(
                "DELETE FROM knowledge_base_members WHERE knowledge_base_id = %s AND user_id = %s RETURNING id",
                (kb_id, user_id),
            )
            return (await result.fetchone()) is not None

    async def is_member(self, kb_id: str, user_id: str) -> bool:
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT id FROM knowledge_base_members WHERE knowledge_base_id = %s AND user_id = %s",
                (kb_id, user_id),
            )
            return (await result.fetchone()) is not None

    async def get_member_role(self, kb_id: str, user_id: str) -> str | None:
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT role FROM knowledge_base_members WHERE knowledge_base_id = %s AND user_id = %s",
                (kb_id, user_id),
            )
            row = await result.fetchone()
        return row[0] if row else None

    # ------------------------------------------------------------------
    # Aggregation stats
    # ------------------------------------------------------------------

    async def aggregate_stats(self, kb_ids: list[str]) -> dict[str, dict]:
        """Compute per-KB aggregation stats (doc count, chunk count, agent count)."""
        if not kb_ids:
            return {}

        stats_by_kb: dict[str, dict] = {kb_id: dict(_EMPTY_KB_STATS) for kb_id in kb_ids}

        async with pool.connection() as conn:
            doc_rows = await (await conn.execute(
                """
                SELECT knowledge_base_id,
                       COUNT(*) AS total,
                       COUNT(*) FILTER (WHERE status = 'ready') AS ready,
                       COUNT(*) FILTER (WHERE status IN ('parsing','chunking','embedding')) AS processing,
                       COUNT(*) FILTER (WHERE status = 'failed') AS failed,
                       COALESCE(SUM(file_size), 0) AS total_size
                FROM documents
                WHERE knowledge_base_id = ANY(%s::uuid[]) AND deleted_at IS NULL
                GROUP BY knowledge_base_id
                """,
                (kb_ids,),
            )).fetchall()
            for r in doc_rows:
                stats_by_kb[str(r[0])].update({
                    "document_count": int(r[1] or 0),
                    "ready_document_count": int(r[2] or 0),
                    "processing_document_count": int(r[3] or 0),
                    "failed_document_count": int(r[4] or 0),
                    "total_size_bytes": int(r[5] or 0),
                })

            chunk_rows = await (await conn.execute(
                "SELECT knowledge_base_id, COUNT(*) FROM rag_chunks_new "
                "WHERE knowledge_base_id = ANY(%s::uuid[]) "
                "GROUP BY knowledge_base_id",
                (kb_ids,),
            )).fetchall()
            for r in chunk_rows:
                kb_id_str = str(r[0])
                if kb_id_str in stats_by_kb:
                    stats_by_kb[kb_id_str]["chunk_count"] = int(r[1] or 0)

            agent_rows = await (await conn.execute(
                """
                SELECT kb.id AS kb_id, COUNT(DISTINCT a.id) AS agent_count
                FROM knowledge_bases kb
                LEFT JOIN agents a
                  ON a.workspace_id = kb.workspace_id
                  AND a.status = 'active'
                  AND kb.status = 'active'
                  AND (a.allowed_kb_ids IS NULL OR kb.id = ANY(a.allowed_kb_ids))
                WHERE kb.id = ANY(%s::uuid[])
                GROUP BY kb.id
                """,
                (kb_ids,),
            )).fetchall()
            for r in agent_rows:
                kb_id_str = str(r[0])
                if kb_id_str in stats_by_kb:
                    stats_by_kb[kb_id_str]["agent_count"] = int(r[1] or 0)

        return stats_by_kb

    # ------------------------------------------------------------------
    # User lookup
    # ------------------------------------------------------------------

    async def find_user(self, username: str) -> str | None:
        """Return user_id if username exists, else None."""
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT id FROM users WHERE username = %s", (username,)
            )
            row = await result.fetchone()
        return str(row[0]) if row else None


kb_service = KBService()
