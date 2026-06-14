"""Permission service for workspace and knowledge base access control.

Two layers:

1. **User path** (legacy): methods take ``user_id``. Used by Sage Chat (JWT-auth'd
   human users), the frontend, and admin tooling.
2. **Principal path** (new): methods take a :class:`Principal`. Dispatch on
   ``principal.type`` and unify user / agent access. Used by the canonical
   :class:`KnowledgeService` and :class:`MemoryService`.

The user path is kept untouched for backward compatibility — Sprint 1 does NOT
refactor the existing API handlers to Principal. That's a Sprint 2 / follow-up.
"""
from typing import List, Optional

from sage.core.database import pool
from sage.modules.knowledge.services.principal import Principal


class PermissionService:
    """Permission service for access control"""

    async def get_user_workspace_role(
        self, user_id: str, workspace_id: str
    ) -> Optional[str]:
        """Get user's role in a workspace"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT role FROM workspace_members
                WHERE user_id = %s AND workspace_id = %s
                """,
                (user_id, workspace_id)
            )
            row = await result.fetchone()
            return row[0] if row else None

    async def get_user_workspaces(self, user_id: str) -> List[dict]:
        """Get all workspaces the user has access to"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT w.id, w.name, w.slug, wm.role, w.created_at
                FROM workspaces w
                JOIN workspace_members wm ON wm.workspace_id = w.id
                WHERE wm.user_id = %s
                ORDER BY w.created_at DESC
                """,
                (user_id,)
            )
            rows = await result.fetchall()
            return [
                {
                    "id": str(row[0]),
                    "name": row[1],
                    "slug": row[2],
                    "role": row[3],
                    "created_at": row[4]
                }
                for row in rows
            ]

    async def check_workspace_access(
        self, user_id: str, workspace_id: str, required_roles: List[str]
    ) -> bool:
        """Check if user has required role in workspace"""
        role = await self.get_user_workspace_role(user_id, workspace_id)
        return role in required_roles if role else False

    async def get_user_knowledge_base_role(
        self, user_id: str, knowledge_base_id: str
    ) -> Optional[str]:
        """Get user's role in a knowledge base"""
        async with pool.connection() as conn:
            # First check workspace role
            result = await conn.execute(
                """
                SELECT wm.role FROM workspace_members wm
                JOIN knowledge_bases kb ON kb.workspace_id = wm.workspace_id
                WHERE wm.user_id = %s AND kb.id = %s
                """,
                (user_id, knowledge_base_id)
            )
            row = await result.fetchone()
            if row and row[0] in ["owner", "admin"]:
                return row[0]  # Workspace owner/admin has full access

            # Then check knowledge base member role
            result = await conn.execute(
                """
                SELECT role FROM knowledge_base_members
                WHERE user_id = %s AND knowledge_base_id = %s
                """,
                (user_id, knowledge_base_id)
            )
            row = await result.fetchone()
            return row[0] if row else None

    async def get_user_allowed_knowledge_bases(
        self, user_id: str, workspace_id: str, include_archived: bool = False
    ) -> List[dict]:
        """Get all knowledge bases user can access in a workspace.

        ``include_archived=False`` (default) returns only active KBs — backwards
        compatible with the original signature. Set to True to include archived
        KBs (used by the Phase 1 management UI's archived filter).
        """
        status_filter = "kb.status IN ('active', 'archived')" if include_archived else "kb.status = 'active'"
        async with pool.connection() as conn:
            # Get knowledge bases where user is:
            # 1. workspace owner/admin (full access), OR
            # 2. explicitly a member of the KB (in knowledge_base_members)
            # 使用 GROUP BY 而非 DISTINCT,允许 ORDER BY 引用未在 SELECT 中的列;
            # 同时把 created_at 一并返回(供上层按时间排序展示)。
            result = await conn.execute(
                f"""
                SELECT kb.id, kb.name, kb.description, kb.status, kb.updated_at,
                       COALESCE(
                         CASE
                           WHEN MAX(wm.role) IN ('owner', 'admin') THEN MAX(wm.role)
                           ELSE MAX(kbm.role)
                         END,
                         'viewer'
                       ) as role,
                       MAX(kb.created_at) as created_at
                FROM knowledge_bases kb
                JOIN workspaces w ON w.id = kb.workspace_id
                LEFT JOIN workspace_members wm ON wm.workspace_id = w.id AND wm.user_id = %s
                LEFT JOIN knowledge_base_members kbm ON kbm.knowledge_base_id = kb.id AND kbm.user_id = %s
                WHERE kb.workspace_id = %s AND {status_filter}
                  AND (
                    (wm.role IN ('owner', 'admin')) OR  -- workspace admin has full access
                    (kbm.user_id IS NOT NULL)  -- explicitly added to KB
                  )
                GROUP BY kb.id, kb.name, kb.description, kb.status, kb.updated_at
                ORDER BY created_at DESC
                """,
                (user_id, user_id, workspace_id)
            )
            rows = await result.fetchall()
            return [
                {
                    "id": str(row[0]),
                    "name": row[1],
                    "description": row[2],
                    "status": row[3],
                    "updated_at": row[4],
                    "role": row[5],
                    "created_at": row[6]
                }
                for row in rows
            ]

    async def check_knowledge_base_access(
        self, user_id: str, knowledge_base_id: str, required_roles: List[str]
    ) -> bool:
        """Check if user has required role in knowledge base"""
        role = await self.get_user_knowledge_base_role(user_id, knowledge_base_id)
        return role in required_roles if role else False

    async def can_access_workspace(
        self, user_id: str, workspace_id: str
    ) -> bool:
        """Check if user can access workspace at all"""
        return await self.check_workspace_access(user_id, workspace_id, ["owner", "admin", "member"])

    async def can_manage_workspace(
        self, user_id: str, workspace_id: str
    ) -> bool:
        """Check if user can manage workspace (owner or admin)"""
        return await self.check_workspace_access(user_id, workspace_id, ["owner", "admin"])

    async def can_access_knowledge_base(
        self, user_id: str, knowledge_base_id: str
    ) -> bool:
        """Check if user can access knowledge base"""
        role = await self.get_user_knowledge_base_role(user_id, knowledge_base_id)
        return role is not None

    async def can_edit_knowledge_base(
        self, user_id: str, knowledge_base_id: str
    ) -> bool:
        """Check if user can edit knowledge base (owner or editor)"""
        return await self.check_knowledge_base_access(user_id, knowledge_base_id, ["owner", "editor"])

    async def can_manage_knowledge_base_members(
        self, user_id: str, knowledge_base_id: str
    ) -> bool:
        """Check if user can manage knowledge base members"""
        return await self.check_knowledge_base_access(user_id, knowledge_base_id, ["owner"])

    # =========================================================================
    # Principal-aware overloads (new). Dispatch on principal.type.
    # Used by KnowledgeService / MemoryService / MCP tool bodies.
    # =========================================================================

    async def can_access_kb(self, principal: Principal, kb_id: str) -> bool:
        """Principal can access the given KB.

        User: delegate to ``can_access_knowledge_base``.
        Agent: KB must be in ``agents.allowed_kb_ids`` (or NULL = all in workspace).
        """
        if principal.is_user:
            return await self.can_access_knowledge_base(principal.user_id, kb_id)
        return await self._can_agent_access_kb(principal.agent_id, kb_id)  # type: ignore[arg-type]

    async def can_read_document(self, principal: Principal, document_id: str) -> bool:
        """Principal can read the given document (via its KB)."""
        async with pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT knowledge_base_id FROM documents WHERE id = %s",
                (document_id,),
            )).fetchone()
        if not row:
            return False
        return await self.can_access_kb(principal, str(row[0]))

    async def list_accessible_kb_ids(
        self, principal: Principal, workspace_id: str
    ) -> List[str]:
        """KB IDs the principal can see in this workspace.

        User: existing ``get_user_allowed_knowledge_bases`` (workspace owner/admin
        blanket access OR explicit KB member).
        Agent: ``agents.allowed_kb_ids`` ∩ active KBs in workspace. Defensive
        intersection in case a KB was deleted after the agent was created.
        """
        if principal.is_user:
            rows = await self.get_user_allowed_knowledge_bases(principal.user_id, workspace_id)
            return [r["id"] for r in rows]
        return await self._list_agent_accessible_kb_ids(principal.agent_id, workspace_id)  # type: ignore[arg-type]

    async def resolve_kb_scope(
        self,
        principal: Principal,
        workspace_id: str,
        requested: Optional[List[str]],
    ) -> List[str]:
        """Effective KB list: principal's scope intersected with ``requested``.

        - ``requested=None`` → principal's full scope (used by chat / MCP where
          the principal chooses).
        - ``requested=[...]`` → intersection with principal's scope. May be empty
          if none of the requested KBs are accessible (caller decides how to
          handle — typically soft-fail with "no accessible KB").
        """
        accessible = set(await self.list_accessible_kb_ids(principal, workspace_id))
        if not requested:
            return sorted(accessible)
        return sorted(accessible & set(requested))

    # ----- private: agent helpers -----

    async def _can_agent_access_kb(self, agent_id: str, kb_id: str) -> bool:
        """True iff ``kb_id`` is in the agent's allowed_kb_ids (or NULL=all)."""
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                SELECT a.allowed_kb_ids, a.workspace_id, a.status,
                       kb.status AS kb_status
                FROM agents a
                LEFT JOIN knowledge_bases kb ON kb.id = %s
                WHERE a.id = %s
                """,
                (kb_id, agent_id),
            )).fetchone()
        if not row:
            return False
        allowed, agent_workspace_id, agent_status, kb_status = row
        if agent_status != "active":
            return False
        if kb_status != "active":
            return False
        if allowed is None:
            # NULL = all active KBs in agent's workspace. We've confirmed the KB
            # is active; check it's in the agent's workspace.
            return await self._kb_in_agent_workspace(agent_id, kb_id)
        return str(kb_id) in {str(x) for x in allowed}

    async def _kb_in_agent_workspace(self, agent_id: str, kb_id: str) -> bool:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                """
                SELECT a.workspace_id, kb.workspace_id
                FROM agents a, knowledge_bases kb
                WHERE a.id = %s AND kb.id = %s
                """,
                (agent_id, kb_id),
            )).fetchone()
        if not row:
            return False
        return str(row[0]) == str(row[1])

    async def _list_agent_accessible_kb_ids(
        self, agent_id: str, workspace_id: str
    ) -> List[str]:
        async with pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT allowed_kb_ids, workspace_id, status FROM agents WHERE id = %s",
                (agent_id,),
            )).fetchone()
            if not row or row[2] != "active":
                return []
            agent_workspace = str(row[1])
            if str(agent_workspace) != str(workspace_id):
                return []
            allowed = row[0]
            if allowed is None:
                # All active KBs in this workspace.
                rows = await (await conn.execute(
                    """
                    SELECT id FROM knowledge_bases
                    WHERE workspace_id = %s AND status = 'active'
                    ORDER BY created_at DESC
                    """,
                    (workspace_id,),
                )).fetchall()
                return [str(r[0]) for r in rows]
            # Defensive intersection with currently-active KBs in this workspace.
            rows = await (await conn.execute(
                """
                SELECT id FROM knowledge_bases
                WHERE workspace_id = %s AND status = 'active' AND id = ANY(%s::uuid[])
                ORDER BY created_at DESC
                """,
                (workspace_id, list(allowed)),
            )).fetchall()
            return [str(r[0]) for r in rows]


permission_service = PermissionService()