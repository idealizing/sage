"""Auth API endpoints"""
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Response, Request
from fastapi.responses import JSONResponse

from sage.modules.auth import (
    hash_password,
    verify_password,
    generate_access_token,
    generate_refresh_token,
    verify_refresh_token,
    get_token_hash,
    UserCreate,
    UserLogin,
    TokenResponse,
    RefreshTokenRequest,
    UserResponse,
    get_current_user
)
from sage.core.database import pool

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserCreate):
    """Register a new user"""
    async with pool.connection() as conn:
        # Check if username exists
        result = await conn.execute(
            "SELECT id FROM users WHERE username = %s",
            (user_data.username,)
        )
        if await result.fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already exists"
            )

        # Create user
        user_id = uuid.uuid4()
        password_hash = hash_password(user_data.password)

        result = await conn.execute(
            """
            INSERT INTO users (id, username, password_hash, display_name, status, created_at, updated_at)
            VALUES (%s, %s, %s, %s, 'active', NOW(), NOW())
            RETURNING id, username, display_name, status, created_at
            """,
            (user_id, user_data.username, password_hash, user_data.display_name)
        )
        row = await result.fetchone()

        # Create default workspace for the user
        workspace_id = uuid.uuid4()
        await conn.execute(
            """
            INSERT INTO workspaces (id, name, slug, created_by, created_at, updated_at)
            VALUES (%s, %s, %s, %s, NOW(), NOW())
            """,
            (workspace_id, f"{user_data.display_name}的工作空间", f"workspace-{user_id}", user_id)
        )

        # Add user as workspace owner
        await conn.execute(
            """
            INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
            VALUES (%s, %s, %s, 'owner', NOW())
            """,
            (uuid.uuid4(), workspace_id, user_id)
        )

    return UserResponse(
        id=str(row[0]),
        username=row[1],
        display_name=row[2],
        status=row[3],
        created_at=row[4]
    )


@router.post("/login", response_model=TokenResponse)
async def login(response: Response, credentials: UserLogin):
    """Login and get tokens"""
    async with pool.connection() as conn:
        # Get user
        result = await conn.execute(
            """
            SELECT id, username, password_hash, display_name, status
            FROM users WHERE username = %s
            """,
            (credentials.username,)
        )
        row = await result.fetchone()

        if not row or not verify_password(credentials.password, row[2]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid username or password"
            )

        if row[4] != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is disabled"
            )

        user_id = str(row[0])
        username = row[1]

        # Generate tokens
        access_data = generate_access_token(user_id, username)
        refresh_data = generate_refresh_token(user_id)

        # Store refresh token hash
        await conn.execute(
            """
            INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (uuid.uuid4(), user_id, refresh_data["refresh_token_hash"], refresh_data["expires_at"])
        )

    # Set refresh token as HttpOnly cookie
    response.set_cookie(
        key="refresh_token",
        value=refresh_data["refresh_token"],
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=30 * 24 * 60 * 60  # 30 days
    )

    return TokenResponse(
        access_token=access_data["access_token"],
        token_type=access_data["token_type"],
        expires_in=access_data["expires_in"]
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(response: Response, request: Request):
    """Refresh access token"""
    refresh_token_value = request.cookies.get("refresh_token")
    if not refresh_token_value:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found"
        )

    # Verify refresh token
    payload = verify_refresh_token(refresh_token_value)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token"
        )

    user_id = payload.get("sub")
    token_hash = get_token_hash(refresh_token_value)

    async with pool.connection() as conn:
        # Check if token exists and not revoked
        result = await conn.execute(
            """
            SELECT id, user_id FROM refresh_tokens
            WHERE token_hash = %s AND user_id = %s AND revoked_at IS NULL AND expires_at > NOW()
            """,
            (token_hash, user_id)
        )
        row = await result.fetchone()

        if not row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token not found or expired"
            )

        # Get user info
        result = await conn.execute(
            "SELECT username FROM users WHERE id = %s",
            (user_id,)
        )
        user_row = await result.fetchone()

        if not user_row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )

        # Generate new access token
        access_data = generate_access_token(user_id, user_row[0])

        # Optionally rotate refresh token
        # Revoke old token
        await conn.execute(
            "UPDATE refresh_tokens SET revoked_at = NOW() WHERE token_hash = %s",
            (token_hash,)
        )

        # Generate new refresh token
        refresh_data = generate_refresh_token(user_id)

        # Store new refresh token
        await conn.execute(
            """
            INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (uuid.uuid4(), user_id, refresh_data["refresh_token_hash"], refresh_data["expires_at"])
        )

    # Set new refresh token cookie
    response.set_cookie(
        key="refresh_token",
        value=refresh_data["refresh_token"],
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=30 * 24 * 60 * 60
    )

    return TokenResponse(
        access_token=access_data["access_token"],
        token_type=access_data["token_type"],
        expires_in=access_data["expires_in"]
    )


@router.post("/logout")
async def logout(
    response: Response,
    request: Request,
    current_user: dict = Depends(get_current_user)
):
    """Logout and revoke refresh token"""
    refresh_token_value = request.cookies.get("refresh_token")
    if refresh_token_value:
        async with pool.connection() as conn:
            await conn.execute(
                "UPDATE refresh_tokens SET revoked_at = NOW() WHERE token_hash = %s",
                (get_token_hash(refresh_token_value),)
            )

    # Clear the refresh token cookie
    response.delete_cookie(key="refresh_token")

    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    """Get current user info"""
    async with pool.connection() as conn:
        result = await conn.execute(
            """
            SELECT id, username, display_name, status, created_at
            FROM users WHERE id = %s
            """,
            (current_user["id"],)
        )
        row = await result.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

    return UserResponse(
        id=str(row[0]),
        username=row[1],
        display_name=row[2],
        status=row[3],
        created_at=row[4]
    )
