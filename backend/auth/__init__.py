"""Auth module"""
from auth.password import hash_password, verify_password
from auth.jwt import (
    generate_access_token,
    generate_refresh_token,
    verify_access_token,
    verify_refresh_token,
    get_token_hash,
    jwt_config
)
from auth.schemas import (
    UserCreate,
    UserLogin,
    TokenResponse,
    RefreshTokenRequest,
    UserResponse,
    UserUpdate
)
from auth.dependencies import get_current_user, optional_auth

__all__ = [
    "hash_password",
    "verify_password",
    "generate_access_token",
    "generate_refresh_token",
    "verify_access_token",
    "verify_refresh_token",
    "get_token_hash",
    "jwt_config",
    "UserCreate",
    "UserLogin",
    "TokenResponse",
    "RefreshTokenRequest",
    "UserResponse",
    "UserUpdate",
    "get_current_user",
    "optional_auth"
]