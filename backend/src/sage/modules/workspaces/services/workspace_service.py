"""Workspace service — workspace CRUD and membership management.

Extracted from ``workspaces/api.py`` so the API layer only handles HTTP
concerns (route wiring, Pydantic schemas).
"""

import uuid
import logging

from sage.core.database import pool

logger = logging.getLogger(__name__)


class WorkspaceService:
    """Workspace and membership persistence."""

    # ------------------------------------------------------------------
    # Workspace CRUD
    # ------------------------------------------------------------------

    async def create_workspace(self, name: str, slug: str, user_id: str) -> dict:
        """Create workspace + add creator as owner. Returns workspace dict."""
        workspace_id = uuid.uuid4()
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                INSERT INTO workspaces (id, name, slug, created_by, created_at, updated_at)
                VALUES (%s, %s, %s, %s, NOW(), NOW())
                RETURNING id, name, slug, created_at
                """,
                (workspace_id, name, slug, user_id),
            )
            row = await result.fetchone()

            await conn.execute(
                """
                INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
                VALUES (%s, %s, %s, 'owner', NOW())
                """,
                (uuid.uuid4(), workspace_id, user_id),
            )

        return {
            "id": str(row[0]),
            "name": row[1],
            "slug": row[2],
            "created_at": row[3],
        }

    async def get_for_user(self, workspace_id: str, user_id: str) -> dict | None:
        """Return workspace dict with the user's role, or None."""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT w.id, w.name, w.slug, wm.role, w.created_at
                FROM workspaces w
                JOIN workspace_members wm ON wm.workspace_id = w.id
                WHERE w.id = %s AND wm.user_id = %s
                """,
                (workspace_id, user_id),
            )
            row = await result.fetchone()
        if not row:
            return None
        return {
            "id": str(row[0]),
            "name": row[1],
            "slug": row[2],
            "role": row[3],
            "created_at": row[4],
        }

    async def update(self, workspace_id: str, name: str) -> dict | None:
        """Update workspace name. Returns updated row or None."""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                UPDATE workspaces SET name = %s, updated_at = NOW()
                WHERE id = %s
                RETURNING id, name, slug, created_at
                """,
                (name, workspace_id),
            )
            row = await result.fetchone()
        if not row:
            return None
        return {
            "id": str(row[0]),
            "name": row[1],
            "slug": row[2],
            "created_at": row[3],
        }

    async def slug_exists(self, slug: str) -> bool:
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT id FROM workspaces WHERE slug = %s", (slug,)
            )
            return (await result.fetchone()) is not None

    # ------------------------------------------------------------------
    # Membership
    # ------------------------------------------------------------------

    async def list_members(self, workspace_id: str) -> list[dict]:
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT wm.user_id, u.username, u.display_name, wm.role, wm.created_at
                FROM workspace_members wm
                JOIN users u ON u.id = wm.user_id
                WHERE wm.workspace_id = %s
                ORDER BY wm.created_at
                """,
                (workspace_id,),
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

    async def add_member(self, workspace_id: str, user_id: str, role: str) -> None:
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
                VALUES (%s, %s, %s, %s, NOW())
                """,
                (uuid.uuid4(), workspace_id, user_id, role),
            )

    async def update_member_role(
        self, workspace_id: str, user_id: str, role: str
    ) -> dict | None:
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                UPDATE workspace_members SET role = %s
                WHERE workspace_id = %s AND user_id = %s
                RETURNING user_id, created_at
                """,
                (role, workspace_id, user_id),
            )
            row = await result.fetchone()
        if not row:
            return None
        return {"user_id": str(row[0]), "created_at": row[1]}

    async def remove_member(self, workspace_id: str, user_id: str) -> bool:
        """Remove member; returns True if a row was deleted."""
        async with pool.connection() as conn:
            result = await conn.execute(
                "DELETE FROM workspace_members WHERE workspace_id = %s AND user_id = %s RETURNING id",
                (workspace_id, user_id),
            )
            return (await result.fetchone()) is not None

    async def is_member(self, workspace_id: str, user_id: str) -> bool:
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT id FROM workspace_members WHERE workspace_id = %s AND user_id = %s",
                (workspace_id, user_id),
            )
            return (await result.fetchone()) is not None

    # ------------------------------------------------------------------
    # User lookup
    # ------------------------------------------------------------------

    async def find_user_by_username(self, username: str) -> str | None:
        """Return user_id if username exists, else None."""
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT id FROM users WHERE username = %s", (username,)
            )
            row = await result.fetchone()
        return str(row[0]) if row else None

    async def get_user_info(self, user_id: str) -> dict | None:
        """Return {username, display_name} for a user_id."""
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT username, display_name FROM users WHERE id = %s", (user_id,)
            )
            row = await result.fetchone()
        if not row:
            return None
        return {"username": row[0], "display_name": row[1]}


workspace_service = WorkspaceService()
