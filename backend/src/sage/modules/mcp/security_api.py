"""
MCP 管理安全模块
- 管理密码验证
- 敏感操作审计日志
"""
import hmac
import logging
from typing import Any

from fastapi import Header, HTTPException

from sage.core.settings import settings

logger = logging.getLogger("mcp.security")

ADMIN_PASSWORD = settings.mcp_admin_password
if not ADMIN_PASSWORD:
    logger.warning("MCP_ADMIN_PASSWORD 未设置，MCP 管理接口已禁用")


def verify_admin_password(password: str) -> bool:
    """常量时间比较，防止时序攻击"""
    if not ADMIN_PASSWORD or not password:
        return False
    return hmac.compare_digest(password, ADMIN_PASSWORD)


async def require_admin_password(x_admin_password: str | None = Header(None)) -> bool:
    """FastAPI 依赖：验证管理密码（必须通过）"""
    if not ADMIN_PASSWORD:
        raise HTTPException(503, detail="MCP 管理接口未配置")
    if not x_admin_password:
        logger.warning("MCP 管理操作缺少密码头")
        raise HTTPException(401, detail="缺少 X-Admin-Password 请求头")

    if not verify_admin_password(x_admin_password):
        logger.warning("MCP 管理操作密码错误")
        raise HTTPException(403, detail="管理密码无效")

    return True


def audit_log(action: str, details: dict[str, Any] | None = None) -> None:
    """记录敏感操作日志"""
    logger.warning("MCP admin action=%s details=%s", action, details or {})
