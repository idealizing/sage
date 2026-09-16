"""Auth dependencies for FastAPI"""
from typing import Optional
from fastapi import Cookie, Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt

from sage.modules.auth.jwt import jwt_config, verify_access_token
from sage.core.database import pool
from sage.modules.knowledge.services.principal import Principal


security = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    access_token: Optional[str] = Cookie(None)
) -> dict:
    """Get current authenticated user from access token"""
    token = None

    # Try Authorization header first
    if credentials:
        token = credentials.credentials
    # Then try cookie
    elif access_token:
        token = access_token

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"}
        )

    payload = verify_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    # Get user from database
    user_id = payload.get("sub")
    async with pool.connection() as conn:
        result = await conn.execute(
            """
            SELECT id, username, display_name, status
            FROM users WHERE id = %s AND status = 'active'
            """,
            (user_id,)
        )
        row = await result.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or disabled"
        )

    user = {
        "id": str(row[0]),
        "username": row[1],
        "display_name": row[2],
        "status": row[3]
    }
    request.state.principal_user_id = user["id"]
    request.state.principal_source = "web"
    return user


async def get_current_principal(
    user: dict = Depends(get_current_user),
    source: str = "web",
) -> Principal:
    """Build a :class:`Principal` for a JWT-authenticated human user.

    Default ``source='web'`` is right for REST/frontend callers. The chat
    endpoint overrides to ``'chat'`` by building a Principal directly from
    its own user_id (the dependency can't know the caller's intent).

    Use this in any endpoint that consumes a capability service.
    """
    return Principal.user(user["id"], source=source)


class OptionalAuth:
    """Optional authentication - returns None if not authenticated"""

    async def __call__(
        self,
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
    ) -> Optional[dict]:
        if not credentials:
            return None

        token = credentials.credentials
        payload = verify_access_token(token)

        if not payload:
            return None

        user_id = payload.get("sub")
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, username, display_name, status
                FROM users WHERE id = %s AND status = 'active'
                """,
                (user_id,)
            )
            row = await result.fetchone()

        if not row:
            return None

        return {
            "id": str(row[0]),
            "username": row[1],
            "display_name": row[2],
            "status": row[3]
        }


optional_auth = OptionalAuth()
