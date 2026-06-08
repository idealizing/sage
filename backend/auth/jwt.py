"""JWT token generation and validation"""
import os
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict, Any

import jwt
from dotenv import load_dotenv

load_dotenv()


class JWTConfig:
    """JWT configuration"""
    # In production, JWT_SECRET_KEY must be explicitly set
    _secret_key = os.getenv("JWT_SECRET_KEY")

    # Allow random key only in DEBUG mode for development convenience
    if _secret_key is None or _secret_key == "":
        if os.getenv("DEBUG", "").lower() == "true":
            SECRET_KEY = secrets.token_hex(32)
            print("⚠️  WARNING: Using random JWT secret (development mode only)")
        else:
            raise ValueError(
                "JWT_SECRET_KEY environment variable must be set in production. "
                "Set JWT_SECRET_KEY or set DEBUG=true for development."
            )
    else:
        SECRET_KEY = _secret_key

    ACCESS_TOKEN_MINUTES = int(os.getenv("JWT_ACCESS_TOKEN_MINUTES", "15"))
    REFRESH_TOKEN_DAYS = int(os.getenv("JWT_REFRESH_TOKEN_DAYS", "30"))
    ALGORITHM = "HS256"


jwt_config = JWTConfig()


def generate_access_token(user_id: str, username: str) -> Dict[str, Any]:
    """Generate access token (short-lived)"""
    exp = datetime.utcnow() + timedelta(minutes=jwt_config.ACCESS_TOKEN_MINUTES)
    payload = {
        "sub": user_id,
        "username": username,
        "type": "access",
        "exp": exp,
        "jti": secrets.token_hex(16)
    }
    token = jwt.encode(payload, jwt_config.SECRET_KEY, algorithm=jwt_config.ALGORITHM)
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": jwt_config.ACCESS_TOKEN_MINUTES * 60
    }


def generate_refresh_token(user_id: str) -> Dict[str, Any]:
    """Generate refresh token (long-lived) and its hash"""
    exp = datetime.utcnow() + timedelta(days=jwt_config.REFRESH_TOKEN_DAYS)
    payload = {
        "sub": user_id,
        "type": "refresh",
        "exp": exp,
        "jti": secrets.token_hex(16)
    }
    token = jwt.encode(payload, jwt_config.SECRET_KEY, algorithm=jwt_config.ALGORITHM)
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    return {
        "refresh_token": token,
        "refresh_token_hash": token_hash,
        "expires_at": exp
    }


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and validate JWT token"""
    try:
        payload = jwt.decode(
            token,
            jwt_config.SECRET_KEY,
            algorithms=[jwt_config.ALGORITHM]
        )
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None


def verify_access_token(token: str) -> Optional[Dict[str, Any]]:
    """Verify access token and return payload"""
    payload = decode_token(token)
    if payload and payload.get("type") == "access":
        return payload
    return None


def verify_refresh_token(token: str) -> Optional[Dict[str, Any]]:
    """Verify refresh token and return payload"""
    payload = decode_token(token)
    if payload and payload.get("type") == "refresh":
        return payload
    return None


def get_token_hash(token: str) -> str:
    """Get SHA-256 hash of token"""
    return hashlib.sha256(token.encode()).hexdigest()