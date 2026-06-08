"""
Embedding 服务封装
使用 GLM-Embedding-3
"""
import os
import numpy as np
from typing import List
from langchain_openai import OpenAIEmbeddings
from rag.config import rag_config


class EmbeddingService:
    """Embedding 服务"""

    def __init__(self):
        self._client = None

    @property
    def client(self) -> OpenAIEmbeddings:
        if self._client is None:
            self._client = OpenAIEmbeddings(
                model=rag_config.EMBEDDING_MODEL_ID,
                api_key=rag_config.EMBEDDING_API_KEY,
                base_url=rag_config.EMBEDDING_BASE_URL,
                dimensions=rag_config.EMBEDDING_DIMS
            )
        return self._client

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """将文本列表向量化"""
        # 同步调用，LangChain OpenAI embeddings 支持异步
        loop = __import__('asyncio').get_event_loop()
        result = await loop.run_in_executor(None, self.client.embed_documents, texts)
        # 确保返回 List[List[float]]
        if result and isinstance(result[0], dict) and 'embedding' in result[0]:
            return [item['embedding'] for item in result]
        return result

    async def embed_query(self, query: str) -> List[float]:
        """将查询向量化"""
        loop = __import__('asyncio').get_event_loop()
        result = await loop.run_in_executor(None, self.client.embed_query, query)
        # 确保返回 List[float]
        if isinstance(result, dict) and 'embedding' in result:
            return result['embedding']
        return result

    def vector_to_db_format(self, vector: List[float]) -> str:
        """将向量转换为 PostgreSQL 向量格式 [x,y,z,...]"""
        return "[" + ",".join(str(x) for x in vector) + "]"

    def vectors_to_db_format(self, vectors: List[List[float]]) -> List[str]:
        """批量转换向量为 PostgreSQL 向量格式"""
        return [self.vector_to_db_format(v) for v in vectors]


# 全局实例
embedding_service = EmbeddingService()