"""Permission service for workspace and knowledge base access control"""
from typing import List, Optional
from uuid import UUID

from sage.core.database import pool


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
        self, user_id: str, workspace_id: str
    ) -> List[dict]:
        """Get all knowledge bases user can access in a workspace"""
        async with pool.connection() as conn:
            # Get knowledge bases where user is:
            # 1. workspace owner/admin (full access), OR
            # 2. explicitly a member of the KB (in knowledge_base_members)
            # 使用 GROUP BY 而非 DISTINCT,允许 ORDER BY 引用未在 SELECT 中的列;
            # 同时把 created_at 一并返回(供上层按时间排序展示)。
            result = await conn.execute(
                """
                SELECT kb.id, kb.name, kb.description, kb.status,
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
                WHERE kb.workspace_id = %s AND kb.status = 'active'
                  AND (
                    (wm.role IN ('owner', 'admin')) OR  -- workspace admin has full access
                    (kbm.user_id IS NOT NULL)  -- explicitly added to KB
                  )
                GROUP BY kb.id, kb.name, kb.description, kb.status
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
                    "role": row[4],
                    "created_at": row[5]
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


permission_service = PermissionService()