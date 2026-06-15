"""User service — user CRUD, auth, and refresh-token management.

Extracted from ``auth/api.py`` so the API layer only handles HTTP concerns
(route wiring, Pydantic schemas, cookie management).
"""

import uuid
import logging

from sage.core.database import pool
from sage.modules.auth.password import hash_password, verify_password

logger = logging.getLogger(__name__)


class UserService:
    """User account and refresh-token persistence."""

    # ------------------------------------------------------------------
    # User CRUD
    # ------------------------------------------------------------------

    async def create_user(
        self, username: str, password: str, display_name: str
    ) -> dict:
        """Create a user row and a personal workspace. Returns the user row dict."""
        user_id = uuid.uuid4()
        password_hash = hash_password(password)

        async with pool.connection() as conn:
            result = await conn.execute(
                """
                INSERT INTO users (id, username, password_hash, display_name, status, created_at, updated_at)
                VALUES (%s, %s, %s, %s, 'active', NOW(), NOW())
                RETURNING id, username, display_name, status, created_at
                """,
                (user_id, username, password_hash, display_name),
            )
            user_row = await result.fetchone()

            workspace_id = uuid.uuid4()
            await conn.execute(
                """
                INSERT INTO workspaces (id, name, slug, created_by, created_at, updated_at)
                VALUES (%s, %s, %s, %s, NOW(), NOW())
                """,
                (workspace_id, f"{display_name}的工作空间", f"workspace-{user_id}", user_id),
            )
            await conn.execute(
                """
                INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
                VALUES (%s, %s, %s, 'owner', NOW())
                """,
                (uuid.uuid4(), workspace_id, user_id),
            )

        return {
            "id": str(user_row[0]),
            "username": user_row[1],
            "display_name": user_row[2],
            "status": user_row[3],
            "created_at": user_row[4],
        }

    async def authenticate(self, username: str, password: str) -> dict | None:
        """Return the user dict if credentials are valid, else None."""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, username, password_hash, display_name, status
                FROM users WHERE username = %s
                """,
                (username,),
            )
            row = await result.fetchone()

        if not row or not verify_password(password, row[2]):
            return None
        if row[4] != "active":
            return None

        return {
            "id": str(row[0]),
            "username": row[1],
            "display_name": row[3],
            "status": row[4],
        }

    async def get_user_by_id(self, user_id: str) -> dict | None:
        """Return user dict by id, or None."""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, username, display_name, status, created_at
                FROM users WHERE id = %s
                """,
                (user_id,),
            )
            row = await result.fetchone()
        if not row:
            return None
        return {
            "id": str(row[0]),
            "username": row[1],
            "display_name": row[2],
            "status": row[3],
            "created_at": row[4],
        }

    async def username_exists(self, username: str) -> bool:
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT id FROM users WHERE username = %s", (username,)
            )
            return (await result.fetchone()) is not None

    # ------------------------------------------------------------------
    # Refresh tokens
    # ------------------------------------------------------------------

    async def create_refresh_token(self, user_id: str, token_hash: str, expires_at) -> str:
        """Store a refresh token; returns its uuid."""
        token_id = uuid.uuid4()
        async with pool.connection() as conn:
            await conn.execute(
                """
                INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at, created_at)
                VALUES (%s, %s, %s, %s, NOW())
                """,
                (token_id, user_id, token_hash, expires_at),
            )
        return str(token_id)

    async def find_valid_refresh_token(self, token_hash: str, user_id: str) -> dict | None:
        """Return token row dict if valid, else None."""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, user_id FROM refresh_tokens
                WHERE token_hash = %s AND user_id = %s AND revoked_at IS NULL AND expires_at > NOW()
                """,
                (token_hash, user_id),
            )
            row = await result.fetchone()
        if not row:
            return None
        return {"id": str(row[0]), "user_id": str(row[1])}

    async def revoke_refresh_token(self, token_hash: str) -> None:
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE refresh_tokens SET revoked_at = NOW() WHERE token_hash = %s",
                (token_hash,),
            )


user_service = UserService()
