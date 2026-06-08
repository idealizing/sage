"""
混合检索器 - 向量检索 + BM25 关键词检索
"""
import math
import re
from typing import List, Dict, Any, Optional
from collections import Counter, defaultdict

from rag.database import vector_store
from rag.embedding import embedding_service


class HybridRetriever:
    """混合检索：向量相似度 + BM25 关键词匹配"""

    def __init__(
        self,
        vector_weight: float = 0.7,
        keyword_weight: float = 0.3,
        top_k: int = 5
    ):
        self.vector_weight = vector_weight
        self.keyword_weight = keyword_weight
        self.top_k = top_k
        # 简单的内存缓存
        self._bm25_cache: Dict[str, Dict] = {}

    async def search(
        self,
        query: str,
        collection_id: Optional[str] = None,
        top_k: int = None,
        use_hybrid: bool = True
    ) -> List[Dict[str, Any]]:
        """混合检索"""
        top_k = top_k or self.top_k
        fetch_k = top_k * 3  # 获取更多结果用于融合

        # 1. 向量检索
        vector_results = await vector_store.search(
            query=query,
            collection_id=collection_id,
            top_k=fetch_k
        )

        if not use_hybrid:
            return vector_results[:top_k]

        # 2. BM25 关键词检索
        keyword_results = await self._bm25_search(
            query=query,
            collection_id=collection_id,
            top_k=fetch_k
        )

        # 3. 分数融合
        fused = self._fuse_results(
            vector_results,
            keyword_results,
            top_k
        )

        return fused

    async def _bm25_search(
        self,
        query: str,
        collection_id: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """BM25 关键词检索"""
        # 简单实现：计算查询词在每个文档中的出现频率
        query_terms = self._tokenize(query)
        if not query_terms:
            return []

        # 从数据库获取所有 chunks
        chunks = await self._get_all_chunks(collection_id)
        if not chunks:
            return []

        # 计算 BM25 分数
        scores = {}
        for chunk in chunks:
            chunk_text = chunk.get("content", "")
            chunk_terms = self._tokenize(chunk_text)

            # 计算 TF
            tf = Counter(chunk_terms)
            query_tf = Counter(query_terms)

            # 计算 BM25 分数
            score = 0.0
            for term in query_terms:
                if term in tf:
                    # 简化的 BM25
                    tf_score = tf[term] / len(chunk_terms)
                    idf = math.log((len(chunks) + 1) / (1 + 1))  # 简化 IDF
                    score += tf_score * idf

            if score > 0:
                scores[chunk.get("content", "")] = score

        # 排序并返回 top_k
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        results = []

        for content, score in sorted_scores[:top_k]:
            # 找到对应的 chunk 信息
            for chunk in chunks:
                if chunk.get("content") == content:
                    results.append({
                        "content": chunk.get("content", ""),
                        "metadata": chunk.get("metadata", {}),
                        "chunk_index": chunk.get("chunk_index", 0),
                        "filename": chunk.get("filename", ""),
                        "file_type": chunk.get("file_type", ""),
                        "similarity": min(score, 1.0),  # 归一化
                        "score_type": "bm25"
                    })
                    break

        return results

    def _fuse_results(
        self,
        vector_results: List[Dict[str, Any]],
        keyword_results: List[Dict[str, Any]],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """融合向量和关键词检索结果"""
        if not vector_results:
            return keyword_results[:top_k]
        if not keyword_results:
            return vector_results[:top_k]

        # 构建内容到分数的映射
        content_scores: Dict[str, Dict] = {}

        # 添加向量检索分数
        max_vector_sim = max((r.get("similarity", 0) for r in vector_results), default=1.0)
        for r in vector_results:
            content = r.get("content", "")
            normalized_score = r.get("similarity", 0) / max_vector_sim if max_vector_sim > 0 else 0
            if content not in content_scores:
                content_scores[content] = {"vector": 0, "keyword": 0, "data": r}
            content_scores[content]["vector"] = normalized_score

        # 添加关键词检索分数
        max_keyword_score = max((r.get("similarity", 0) for r in keyword_results), default=1.0)
        for r in keyword_results:
            content = r.get("content", "")
            normalized_score = r.get("similarity", 0) / max_keyword_score if max_keyword_score > 0 else 0
            if content not in content_scores:
                content_scores[content] = {"vector": 0, "keyword": 0, "data": r}
            content_scores[content]["keyword"] = normalized_score

        # 计算融合分数
        fused = []
        for content, scores in content_scores.items():
            fused_score = (
                self.vector_weight * scores["vector"] +
                self.keyword_weight * scores["keyword"]
            )
            data = scores["data"]
            data["similarity"] = fused_score
            data["score_type"] = "hybrid"
            fused.append(data)

        # 按融合分数排序
        fused.sort(key=lambda x: x.get("similarity", 0), reverse=True)

        return fused[:top_k]

    async def _get_all_chunks(self, collection_id: Optional[str] = None) -> List[Dict]:
        """获取所有 chunks 用于 BM25 检索"""
        from db.connection import pool
        import json

        async with pool.connection() as conn:
            if collection_id:
                result = await conn.execute("""
                    SELECT c.content, c.metadata, c.chunk_index, d.filename, d.file_type
                    FROM rag_chunks c
                    JOIN rag_documents d ON d.id = c.document_id
                    WHERE d.collection_id = %s
                """, (collection_id,))
            else:
                result = await conn.execute("""
                    SELECT c.content, c.metadata, c.chunk_index, d.filename, d.file_type
                    FROM rag_chunks c
                    JOIN rag_documents d ON d.id = c.document_id
                """)

            rows = await result.fetchall()
            return [
                {
                    "content": row[0],
                    "metadata": json.loads(row[1]) if row[1] else {},
                    "chunk_index": row[2],
                    "filename": row[3],
                    "file_type": row[4]
                }
                for row in rows
            ]

    def _tokenize(self, text: str) -> List[str]:
        """简单分词"""
        # 转小写，去除标点，分词
        text = text.lower()
        # 去除特殊字符，保留字母数字和中文
        text = re.sub(r'[^\w\s一-鿿]', ' ', text)
        words = text.split()
        # 过滤过短的词
        return [w for w in words if len(w) > 1]


# 全局实例
hybrid_retriever = HybridRetriever()