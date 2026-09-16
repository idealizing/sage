"""Auth API endpoints"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status, Response, Request

from sage.modules.auth import (
    generate_access_token,
    generate_refresh_token,
    verify_refresh_token,
    get_token_hash,
    UserCreate,
    UserLogin,
    TokenResponse,
    UserResponse,
    get_current_user,
)
from sage.modules.auth.services.user_service import user_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserCreate):
    """Register a new user"""
    if await user_service.username_exists(user_data.username):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already exists",
        )

    user = await user_service.create_user(
        user_data.username, user_data.password, user_data.display_name
    )
    return UserResponse(**user)


@router.post("/login", response_model=TokenResponse)
async def login(response: Response, credentials: UserLogin):
    """Login and get tokens"""
    user = await user_service.authenticate(credentials.username, credentials.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    if user["status"] != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    # Generate tokens
    access_data = generate_access_token(user["id"], user["username"])
    refresh_data = generate_refresh_token(user["id"])

    # Store refresh token
    await user_service.create_refresh_token(
        user["id"],
        refresh_data["refresh_token_hash"],
        refresh_data["expires_at"],
    )

    # Set refresh token as HttpOnly cookie
    response.set_cookie(
        key="refresh_token",
        value=refresh_data["refresh_token"],
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=30 * 24 * 60 * 60,
    )

    return TokenResponse(
        access_token=access_data["access_token"],
        token_type=access_data["token_type"],
        expires_in=access_data["expires_in"],
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(response: Response, request: Request):
    """Refresh access token"""
    refresh_token_value = request.cookies.get("refresh_token")
    if not refresh_token_value:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found",
        )

    payload = verify_refresh_token(refresh_token_value)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    user_id = payload.get("sub")
    token_hash = get_token_hash(refresh_token_value)

    token_row = await user_service.find_valid_refresh_token(token_hash, user_id)
    if not token_row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found or expired",
        )

    user = await user_service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    if user["status"] != "active":
        raise HTTPException(status_code=403, detail="User account is disabled")

    access_data = generate_access_token(user_id, user["username"])

    # Rotate refresh token
    await user_service.revoke_refresh_token(token_hash)
    refresh_data = generate_refresh_token(user_id)
    await user_service.create_refresh_token(
        user_id,
        refresh_data["refresh_token_hash"],
        refresh_data["expires_at"],
    )

    response.set_cookie(
        key="refresh_token",
        value=refresh_data["refresh_token"],
        httponly=True,
        secure=True,
        samesite="lax",
        max_age=30 * 24 * 60 * 60,
    )

    return TokenResponse(
        access_token=access_data["access_token"],
        token_type=access_data["token_type"],
        expires_in=access_data["expires_in"],
    )


@router.post("/logout")
async def logout(
    response: Response,
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    """Logout and revoke refresh token"""
    refresh_token_value = request.cookies.get("refresh_token")
    if refresh_token_value:
        await user_service.revoke_refresh_token(
            get_token_hash(refresh_token_value)
        )

    response.delete_cookie(key="refresh_token")
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    """Get current user info"""
    user = await user_service.get_user_by_id(current_user["id"])
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return UserResponse(**user)
