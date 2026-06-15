"""
MCP 配置管理 - JSON 文件持久化
"""
import json
import logging
import os
import asyncio
from typing import Dict, List, Optional, Literal
from datetime import datetime
from pydantic import BaseModel, Field, field_validator
from uuid import uuid4
import aiofiles

from sage.core.settings import settings

logger = logging.getLogger(__name__)


# 数据目录（使用相对路径，基于项目根目录）
DATA_DIR = settings.mcp_data_dir
SERVERS_FILE = DATA_DIR / "mcp_servers.json"


class MCPServerConfig(BaseModel):
    """MCP 服务器配置模型"""
    id: str = Field(default_factory=lambda: str(uuid4()))
    name: str = Field(..., description="显示名称，如 fetch, filesystem")
    transport_type: Literal["stdio", "sse", "streamable-http"] = "stdio"

    # stdio 模式配置
    command: Optional[str] = Field(default=None, description="执行命令（stdio 模式必填）")
    args: List[str] = Field(default_factory=list, description="参数列表")
    env_vars: Dict[str, str] = Field(default_factory=dict, description="环境变量")

    # sse / streamable-http 模式配置
    url: Optional[str] = None
    headers: Optional[Dict[str, str]] = Field(default=None, description="HTTP headers，如 Authorization")

    # 运行时状态
    status: Literal["active", "inactive", "error", "connecting", "restarting"] = "inactive"
    error_message: Optional[str] = None

    # 启动控制
    auto_start: bool = Field(default=True, description="应用启动时是否自动启动此 MCP")

    # 元数据
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())

    @field_validator('command')
    @classmethod
    def validate_command(cls, v: Optional[str], info) -> Optional[str]:
        """安全验证：stdio 模式下限制可执行命令"""
        if v is None:
            return v
        # 只在 stdio 模式下验证命令白名单
        transport = info.data.get('transport_type', 'stdio')
        if transport == 'stdio':
            allowed = {'npx', 'uvx', 'python', 'python3', 'node', 'docker', 'deno'}
            if v not in allowed:
                raise ValueError(f"命令 '{v}' 不在白名单中。允许: {allowed}")
        return v


class MCPConfigManager:
    """
    MCP 配置管理器
    - JSON 文件持久化
    - 内存缓存加速读取
    """

    def __init__(self):
        self._cache: Dict[str, MCPServerConfig] = {}
        self._lock = asyncio.Lock()
        self._initialized = False

    async def initialize(self):
        """初始化：确保目录和文件存在"""
        if self._initialized:
            return

        async with self._lock:
            DATA_DIR.mkdir(parents=True, exist_ok=True)

            if not SERVERS_FILE.exists():
                await self._save_file({})

            await self._load_to_cache()
            self._initialized = True
            logger.info("MCP config storage loaded: %d configs", len(self._cache))

    async def _load_to_cache(self):
        """从文件加载到内存缓存"""
        try:
            if not SERVERS_FILE.exists():
                self._cache = {}
                return

            async with aiofiles.open(SERVERS_FILE, 'r', encoding='utf-8') as f:
                content = await f.read()
                data = json.loads(content) if content else {}

            self._cache = {k: MCPServerConfig(**v) for k, v in data.items()}
        except json.JSONDecodeError:
            self._cache = {}
        except Exception as e:
            logger.warning("MCP config load failed: %s", e)
            self._cache = {}

    async def _save_file(self, data: dict):
        """保存到文件（原子写入）"""
        temp_path = SERVERS_FILE.with_suffix('.tmp')
        async with aiofiles.open(temp_path, 'w', encoding='utf-8') as f:
            await f.write(json.dumps(data, indent=2, ensure_ascii=False, default=str))
        os.replace(temp_path, SERVERS_FILE)

    async def _persist(self):
        """将缓存持久化到文件"""
        data = {k: v.model_dump() for k, v in self._cache.items()}
        await self._save_file(data)

    # ==================== CRUD 操作 ====================

    async def create(self, config: MCPServerConfig) -> MCPServerConfig:
        """创建新配置"""
        async with self._lock:
            if config.id in self._cache:
                raise ValueError(f"配置 ID {config.id} 已存在")

            config.created_at = datetime.now().isoformat()
            config.updated_at = config.created_at
            self._cache[config.id] = config
            await self._persist()

        return config

    async def get(self, config_id: str) -> Optional[MCPServerConfig]:
        """获取单个配置"""
        return self._cache.get(config_id)

    async def get_all(self) -> List[MCPServerConfig]:
        """获取所有配置"""
        return list(self._cache.values())

    async def get_active(self) -> List[MCPServerConfig]:
        """获取所有活跃（已启动）的配置"""
        return [c for c in self._cache.values() if c.status == "active"]

    async def get_auto_start_configs(self) -> List[MCPServerConfig]:
        """获取启动时应自动启动的配置（auto_start=True 且非 inactive）"""
        return [
            c for c in self._cache.values()
            if c.auto_start and c.status not in ["inactive", "deleted"]
        ]

    async def update(self, config_id: str, updates: dict) -> Optional[MCPServerConfig]:
        """更新配置"""
        async with self._lock:
            if config_id not in self._cache:
                return None

            config = self._cache[config_id]
            for key, value in updates.items():
                if key in ['id', 'created_at']:
                    continue
                if hasattr(config, key):
                    setattr(config, key, value)

            config.updated_at = datetime.now().isoformat()
            await self._persist()

        return config

    async def update_status(self, config_id: str, status: str, error_msg: str = None) -> bool:
        """更新状态"""
        result = await self.update(config_id, {"status": status, "error_message": error_msg})
        return result is not None

    async def delete(self, config_id: str) -> bool:
        """删除配置"""
        async with self._lock:
            if config_id not in self._cache:
                return False
            del self._cache[config_id]
            await self._persist()
        return True


# 全局实例
mcp_config_manager = MCPConfigManager()


async def init_mcp_storage():
    """应用启动时调用，初始化存储"""
    await mcp_config_manager.initialize()
