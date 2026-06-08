"""RAG Agent tools - New version with hybrid retrieval"""
import json
from typing import Optional, List, Dict, Any
from langchain_core.tools import tool

from rag.services.hybrid_retrieval import hybrid_retrieval
from rag.services.permission_service import permission_service
from db.connection import pool


@tool
async def search_knowledge_base_v2(
    query: str,
    knowledge_base_ids: List[str],
    top_k: int = 3,
    filters: Optional[Dict[str, Any]] = None
) -> str:
    """搜索知识库中的相关内容（企业版）。

    当用户提问的问题可能存在于已上传的文档中时，使用此工具进行检索。

    Args:
        query: 搜索查询（如"如何安装 Python"）
        knowledge_base_ids: 知识库ID列表，必须提供
        top_k: 返回最相关的片段数量（默认3）
        filters: 可选过滤条件，如 {"document_id": "xxx"}

    Returns:
        相关文��片段列表（包含内容、来源文件、相似度、页码）
    """
    try:
        if not knowledge_base_ids:
            return "错误：必须提供知识库ID列表 (knowledge_base_ids)"

        # 执行混合检索
        result = await hybrid_retrieval.search(
            query=query,
            knowledge_base_ids=knowledge_base_ids,
            filters=filters,
            top_k=top_k,
            search_types=["vector", "fulltext"]
        )

        if not result.chunks:
            return "未找到相关内容。请确保知识库中已有上传的文档。"

        # 获取文档信息
        doc_info = {}
        async with pool.connection() as conn:
            for chunk in result.chunks:
                result_fetch = await conn.execute(
                    "SELECT filename FROM documents WHERE id = %s",
                    (chunk.document_id,)
                )
                row = await result_fetch.fetchone()
                if row:
                    doc_info[chunk.document_id] = row[0]

        # 格式化输出
        output = f"找到 {len(result.chunks)} 条相关文档：\n\n"
        for i, chunk in enumerate(result.chunks, 1):
            filename = doc_info.get(chunk.document_id, "未知文件")
            page_info = f"第{chunk.page_start}页" if chunk.page_start == chunk.page_end else f"第{chunk.page_start}-{chunk.page_end}页"

            output += f"**【{i}】{filename} ({page_info})**\n"
            output += f"   相关度: {chunk.score:.2%} ({chunk.search_type})\n"
            output += f"   片段ID: {chunk.chunk_id}\n"
            output += f"```\n{chunk.content[:500]}"
            if len(chunk.content) > 500:
                output += "...（省略）"
            output += "\n```\n\n"

        output += f"检索耗时: {result.query_time_ms}ms"

        return output

    except Exception as e:
        return f"检索失败: {str(e)}"


@tool
async def get_chunk_by_id(
    chunk_id: str,
    include_context: bool = True
) -> str:
    """根据 chunk ID 获取详细内容。

    Args:
        chunk_id: 片段ID
        include_context: 是否包含上下文（父 chunk）

    Returns:
        片段详细内容
    """
    try:
        async with pool.connection() as conn:
            if include_context:
                result = await conn.execute(
                    """
                    SELECT content, context_content, page_start, page_end,
                           section_path, document_id
                    FROM rag_chunks_new
                    WHERE id = %s
                    """,
                    (chunk_id,)
                )
            else:
                result = await conn.execute(
                    """
                    SELECT content, page_start, page_end,
                           section_path, document_id
                    FROM rag_chunks_new
                    WHERE id = %s
                    """,
                    (chunk_id,)
                )

            row = await result.fetchone()
            if not row:
                return f"未找到 ID 为 {chunk_id} 的片段"

            if include_context:
                content, context, page_start, page_end, section_path, doc_id = row
                output = f"**片段内容：**\n{content}\n\n"
                output += f"**上下文（父 chunk）：**\n{context}\n\n"
                output += f"**页码：** {page_start}-{page_end}\n"
            else:
                content, page_start, page_end, section_path, doc_id = row
                output = f"**片段内容：**\n{content}\n\n"
                output += f"**页码：** {page_start}-{page_end}\n"

            # 获取文档名
            result2 = await conn.execute(
                "SELECT filename FROM documents WHERE id = %s",
                (doc_id,)
            )
            row2 = await result2.fetchone()
            if row2:
                output += f"**来源文件：** {row2[0]}\n"

            return output

    except Exception as e:
        return f"获取片段失败: {str(e)}"


# Export tools for agent
RAG_TOOLS_V2 = [search_knowledge_base_v2, get_chunk_by_id]