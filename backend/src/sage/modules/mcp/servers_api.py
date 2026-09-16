"""
MCP 管理 API
- 增删改查 MCP 配置
- 启动/停止 MCP 服务
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from sage.modules.mcp.security_api import require_admin_password, audit_log
from sage.modules.mcp.mcp_config import mcp_config_manager, MCPServerConfig
from sage.modules.mcp.mcp_manager import mcp_manager

router = APIRouter(prefix="/admin/mcp-servers", tags=["MCP管理"])


# ==================== 请求/响应模型 ====================

class MCPServerCreate(BaseModel):
    name: str = Field(..., description="MCP 显示名称")
    transport_type: str = Field(default="stdio", description="传输类型: stdio/sse/streamable-http")
    command: Optional[str] = Field(default=None, description="执行命令 (stdio 模式必填)")
    args: List[str] = Field(default_factory=list, description="参数列表")
    env_vars: dict = Field(default_factory=dict, description="环境变量")
    url: Optional[str] = Field(default=None, description="SSE/streamable-http 模式 URL")
    headers: Optional[dict] = Field(default=None, description="HTTP headers（认证用）")


class MCPServerResponse(BaseModel):
    id: str
    name: str
    transport_type: str
    command: Optional[str] = None
    args: List[str]
    status: str
    url: Optional[str] = None
    tools_count: int = 0
    tools: List[str] = []
    error_message: Optional[str] = None


# ==================== 管理 API ====================

@router.post("", response_model=MCPServerResponse)
async def create_mcp_server(
    config: MCPServerCreate,
    authorized: bool = Depends(require_admin_password)
):
    """创建新的 MCP 配置（默认不启动）"""
    try:
        mcp_config = MCPServerConfig(
            name=config.name,
            transport_type=config.transport_type,
            command=config.command,
            args=config.args,
            env_vars=config.env_vars,
            url=config.url,
            headers=config.headers,
            status="inactive"
        )

        saved_config = await mcp_config_manager.create(mcp_config)
        audit_log("创建MCP", {"id": saved_config.id, "name": saved_config.name})

        return MCPServerResponse(
            id=saved_config.id,
            name=saved_config.name,
            transport_type=saved_config.transport_type,
            command=saved_config.command,
            args=saved_config.args,
            status=saved_config.status,
            url=saved_config.url
        )

    except ValueError as e:
        raise HTTPException(400, detail=str(e))


@router.get("", response_model=List[MCPServerResponse])
async def list_mcp_servers(
    authorized: bool = Depends(require_admin_password)
):
    """获取所有 MCP 配置及运行状态（需要管理员密码）"""
    configs = await mcp_config_manager.get_all()

    return [
        MCPServerResponse(
            id=c.id,
            name=c.name,
            transport_type=c.transport_type,
            command=c.command,
            args=c.args,
            status=mcp_manager.get_server_status(c.id)["status"],
            url=c.url,
            tools_count=mcp_manager.get_server_status(c.id).get("tools_count", 0),
            tools=mcp_manager.get_server_status(c.id).get("tools", []),
            error_message=c.error_message
        )
        for c in configs
    ]


@router.get("/{mcp_id}", response_model=MCPServerResponse)
async def get_mcp_server(
    mcp_id: str,
    authorized: bool = Depends(require_admin_password)
):
    """获取单个 MCP 详情。"""
    config = await mcp_config_manager.get(mcp_id)
    if not config:
        raise HTTPException(404, detail="MCP 配置不存在")

    status = mcp_manager.get_server_status(mcp_id)

    return MCPServerResponse(
        id=config.id,
        name=config.name,
        transport_type=config.transport_type,
        command=config.command,
        args=config.args,
        status=status["status"],
        url=config.url,
        tools_count=status.get("tools_count", 0),
        tools=status.get("tools", []),
        error_message=config.error_message
    )


@router.delete("/{mcp_id}")
async def delete_mcp_server(
    mcp_id: str,
    authorized: bool = Depends(require_admin_password)
):
    """删除 MCP 配置"""
    if mcp_id in mcp_manager.sessions:
        await mcp_manager.stop_server(mcp_id)

    success = await mcp_config_manager.delete(mcp_id)
    if not success:
        raise HTTPException(404, detail="MCP 配置不存在")

    audit_log("删除MCP", {"id": mcp_id})
    return {"success": True, "message": "已删除"}


@router.post("/{mcp_id}/start")
async def start_mcp_server(
    mcp_id: str,
    authorized: bool = Depends(require_admin_password)
):
    """启动 MCP 服务（需要管理员密码）"""
    config = await mcp_config_manager.get(mcp_id)
    if not config:
        raise HTTPException(404, detail="MCP 配置不存在")

    try:
        await mcp_manager.start_server(mcp_id)
        audit_log("启动MCP", {"id": mcp_id, "name": config.name})
        return {"success": True, "message": "已启动"}
    except Exception as e:
        raise HTTPException(500, detail=f"启动失败: {str(e)}")


@router.post("/{mcp_id}/stop")
async def stop_mcp_server(
    mcp_id: str,
    authorized: bool = Depends(require_admin_password)
):
    """停止 MCP 服务（需要管理员密码）"""
    config = await mcp_config_manager.get(mcp_id)
    if not config:
        raise HTTPException(404, detail="MCP 配置不存在")

    success = await mcp_manager.stop_server(mcp_id)
    if success:
        audit_log("停止MCP", {"id": mcp_id, "name": config.name})

    return {"success": success, "message": "已停止" if success else "未运行"}


@router.post("/{mcp_id}/restart")
async def restart_mcp_server(
    mcp_id: str,
    authorized: bool = Depends(require_admin_password)
):
    """重启 MCP 服务。"""
    config = await mcp_config_manager.get(mcp_id)
    if not config:
        raise HTTPException(404, detail="MCP 配置不存在")

    try:
        await mcp_manager.restart_server(mcp_id)
        audit_log("重启MCP", {"id": mcp_id, "name": config.name})
        return {"success": True, "message": "已重启"}
    except Exception as e:
        raise HTTPException(500, detail=f"重启失败: {str(e)}")
