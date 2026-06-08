"""
全局记忆存储层
- AsyncPostgresStore with pgvector 语义检索
- 连接池管理
- 初始化 setup()
"""
import os
from langgraph.store.postgres.aio import AsyncPostgresStore
from db.config import db_config

# 全局存储实例
_store: AsyncPostgresStore | None = None
_store_ctx = None  # 保存上下文管理器


async def init_store() -> AsyncPostgresStore:
    """初始化全局记忆存储（应用启动时调用）"""
    global _store, _store_ctx

    if _store is None:
        # 检查是否配置了 embedding（用于 pgvector 语义检索）
        embedding_base_url = os.getenv("EMBEDDING_BASE_URL")
        embedding_api_key = os.getenv("EMBEDDING_API_KEY")
        # 支持两种变量名：EMBEDDING_MODEL 或 EMBEDDING_MODEL_ID
        embedding_model = os.getenv("EMBEDDING_MODEL") or os.getenv("EMBEDDING_MODEL_ID")
        # GLM-Embedding-3 默认维度是 2048，但 pgvector HNSW 索引最大支持 2000
        # 所以推荐使用 1024 维度（支持 256/512/1024/2048）
        embedding_dims = int(os.getenv("EMBEDDING_DIMS", "1024"))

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
                print(f"✅ 已配置 pgvector 语义检索 (model={embedding_model}, dims={embedding_dims})")
            except Exception as e:
                print(f"⚠️ Embedding 初始化失败，将使用关键词检索: {e}")
        else:
            missing = []
            if not embedding_base_url:
                missing.append("EMBEDDING_BASE_URL")
            if not embedding_api_key:
                missing.append("EMBEDDING_API_KEY")
            if not embedding_model:
                missing.append("EMBEDDING_MODEL_ID")
            print(f"ℹ️ 未配置 Embedding，将使用关键词检索（设置 {'/'.join(missing)} 启用语义检索）")

        # from_conn_string 返回异步上下文管理器
        _store_ctx = AsyncPostgresStore.from_conn_string(
            db_config.DATABASE_URL,
            pool_config={"min_size": 2, "max_size": 10},
            index=index_config
        )

        # 进入上下文，获取 store 实例
        _store = await _store_ctx.__aenter__()

        # 创建表和索引
        await _store.setup()
        print("✅ 记忆存储层初始化完成")

    return _store


async def close_store():
    """关闭存储连接（应用关闭时调用）"""
    global _store, _store_ctx
    if _store_ctx:
        try:
            await _store_ctx.__aexit__(None, None, None)
        except Exception as e:
            print(f"⚠️ 关闭存储连接时出错: {e}")
        finally:
            _store = None
            _store_ctx = None


def get_store() -> AsyncPostgresStore:
    """获取已初始化的存储实例"""
    if _store is None:
        raise RuntimeError("Store not initialized. Call init_store() first.")
    return _store
