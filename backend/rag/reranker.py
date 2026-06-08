"""
重排序器 - 对检索结果进行重排序
"""
import re
from typing import List, Dict, Any
from collections import Counter


class Reranker:
    """简单重排序器 - 基于相关性特征重新评分"""

    def __init__(self, top_k: int = 5):
        self.top_k = top_k

    async def rerank(
        self,
        query: str,
        results: List[Dict[str, Any]],
        top_k: int = None
    ) -> List[Dict[str, Any]]:
        """对检索结果重排序"""
        if not results:
            return []

        top_k = top_k or self.top_k

        # 计算每个结果的相关性分数
        scored_results = []
        for result in results:
            score = self._calculate_relevance(query, result)
            result["rerank_score"] = score
            scored_results.append(result)

        # 按相关性分数排序
        scored_results.sort(key=lambda x: x.get("rerank_score", 0), reverse=True)

        return scored_results[:top_k]

    def _calculate_relevance(self, query: str, result: Dict[str, Any]) -> float:
        """计算相关性分数"""
        query_terms = set(self._tokenize(query))
        content = result.get("content", "")

        if not content:
            return 0.0

        content_terms = set(self._tokenize(content))

        # 1. 精确匹配分数
        exact_match = 0.0
        for term in query_terms:
            if term in content:
                exact_match += 1.0
        exact_score = exact_match / len(query_terms) if query_terms else 0.0

        # 2. 位置分数（查询词出现在开头更有相关性）
        position_score = 0.0
        content_lower = content.lower()
        for term in query_terms:
            pos = content_lower.find(term)
            if pos >= 0:
                # 越靠前分数越高
                position_score += 1.0 - (pos / len(content))

        position_score = position_score / len(query_terms) if query_terms else 0.0

        # 3. 长度惩罚（太短或太长的片段可能不太相关）
        content_len = len(content)
        if content_len < 50:
            length_penalty = 0.5
        elif content_len > 2000:
            length_penalty = 0.7
        else:
            length_penalty = 1.0

        # 4. 原始相似度
        original_similarity = result.get("similarity", 0.5)

        # 综合分数
        final_score = (
            0.3 * exact_score +
            0.2 * position_score +
            0.2 * length_penalty +
            0.3 * original_similarity
        )

        return min(final_score, 1.0)

    def _tokenize(self, text: str) -> List[str]:
        """简单分词"""
        text = text.lower()
        text = re.sub(r'[^\w\s一-鿿]', ' ', text)
        words = text.split()
        return [w for w in words if len(w) > 1]

    async def rerank_with_context(
        self,
        query: str,
        results: List[Dict[str, Any]],
        context: str = ""
    ) -> List[Dict[str, Any]]:
        """带上下文的重排序（考虑与对话历史的关联）"""
        # 如果有上下文，提取关键词
        if context:
            context_terms = set(self._tokenize(context))
            query_terms = set(self._tokenize(query))

            # 计算上下文相关性
            context_overlap = len(context_terms & query_terms)
            context_boost = min(context_overlap / 10, 0.2)  # 最多增加 0.2
        else:
            context_boost = 0

        # 先进行基础重排序
        reranked = await self.rerank(query, results, len(results))

        # 应用上下文提升
        for result in reranked:
            result["rerank_score"] = min(result.get("rerank_score", 0) + context_boost, 1.0)

        # 重新排序
        reranked.sort(key=lambda x: x.get("rerank_score", 0), reverse=True)

        return reranked[:self.top_k]


# 全局实例
reranker = Reranker()