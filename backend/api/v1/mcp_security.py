"""
MCP 管理安全模块
- 管理密码验证
- 敏感操作审计日志
"""
import os
import hmac
import secrets
import logging
from fastapi import HTTPException, Header
from typing import Optional

logger = logging.getLogger("mcp.security")

# 从环境变量读取管理密码，未设置则生成随机密码
ADMIN_PASSWORD = os.getenv("MCP_ADMIN_PASSWORD")
if not ADMIN_PASSWORD:
    ADMIN_PASSWORD = secrets.token_urlsafe(32)
    logger.warning(f"⚠️  MCP_ADMIN_PASSWORD 未设置，已生成随机密码: {ADMIN_PASSWORD}")


def verify_admin_password(password: str) -> bool:
    """常量时间比较，防止时序攻击"""
    if not password:
        return False
    return hmac.compare_digest(password, ADMIN_PASSWORD)


async def require_admin_password(x_admin_password: Optional[str] = Header(None)):
    """FastAPI 依赖：验证管理密码（必须通过）"""
    if not x_admin_password:
        logger.warning("❌ MCP 管理操作缺少密码头")
        raise HTTPException(401, detail="缺少 X-Admin-Password 请求头")

    if not verify_admin_password(x_admin_password):
        logger.warning("❌ MCP 管理操作密码错误")
        raise HTTPException(403, detail="管理密码无效")

    return True


async def optional_admin_password(x_admin_password: Optional[str] = Header(None)):
    """FastAPI 依赖：可选验证管理密码（不强制）"""
    # 允许无密码访问，返回 True
    if x_admin_password and verify_admin_password(x_admin_password):
        return True
    return True


def audit_log(action: str, details: dict = None):
    """记录敏感操作日志"""
    logger.warning(f"[MCP审计] 操作: {action}, 详情: {details or {}}")
