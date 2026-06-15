"""
全局记忆存储层
- AsyncPostgresStore with pgvector 语义检索
- 连接池管理
- 初始化 setup()
"""
import logging
from langgraph.store.postgres.aio import AsyncPostgresStore
from sage.core.settings import settings

logger = logging.getLogger(__name__)

# 全局存储实例
_store: AsyncPostgresStore | None = None
_store_ctx = None  # 保存上下文管理器


async def init_store() -> AsyncPostgresStore:
    """初始化全局记忆存储（应用启动时调用）"""
    global _store, _store_ctx

    if _store is None:
        # 检查是否配置了 embedding（用于 pgvector 语义检索）
        embedding_base_url = settings.embedding_base_url
        embedding_api_key = settings.embedding_api_key
        # 支持两种变量名：EMBEDDING_MODEL 或 EMBEDDING_MODEL_ID
        embedding_model = settings.embedding_model_id
        # GLM-Embedding-3 默认维度是 2048，但 pgvector HNSW 索引最大支持 2000
        # 所以推荐使用 1024 维度（支持 256/512/1024/2048）
        embedding_dims = settings.embedding_dims

        index_config = None
        if embedding_base_url and embedding_api_key and embedding_model:
            # 配置 pgvector 语义检索
            try:
                from langchain.embeddings import init_embeddings

                embeddings = init_embeddings(
                    model=f"openai:{embedding_model}",
                    base_url=embedding_base_url,
                    api_key=embedding_api_key,
                    dimensions=embedding_dims  # 控制输出维度
                )

                index_config = {
                    "dims": embedding_dims,
                    "embed": embeddings,
                    "fields": ["content"]  # 对 content 字段建立向量索引
                }
                logger.info("pgvector semantic search configured (model=%s, dims=%d)",
                            embedding_model, embedding_dims)
            except Exception as e:
                logger.warning("Embedding init failed, falling back to keyword search: %s", e)
        else:
            missing = []
            if not embedding_base_url:
                missing.append("EMBEDDING_BASE_URL")
            if not embedding_api_key:
                missing.append("EMBEDDING_API_KEY")
            if not embedding_model:
                missing.append("EMBEDDING_MODEL_ID")
            logger.info("Embedding not configured, using keyword search (set %s to enable semantic search)",
                        "/".join(missing))

        # from_conn_string 返回异步上下文管理器
        _store_ctx = AsyncPostgresStore.from_conn_string(
            settings.database_url,
            pool_config={"min_size": 2, "max_size": 10},
            index=index_config
        )

        # 进入上下文，获取 store 实例
        _store = await _store_ctx.__aenter__()

        # 创建表和索引
        await _store.setup()
        logger.info("Memory store layer initialized")

    return _store


async def close_store():
    """关闭存储连接（应用关闭时调用）"""
    global _store, _store_ctx
    if _store_ctx:
        try:
            await _store_ctx.__aexit__(None, None, None)
        except Exception as e:
            logger.warning("Error closing store connection: %s", e)
        finally:
            _store = None
            _store_ctx = None


def get_store() -> AsyncPostgresStore:
    """获取已初始化的存储实例"""
    if _store is None:
        raise RuntimeError("Store not initialized. Call init_store() first.")
    return _store
