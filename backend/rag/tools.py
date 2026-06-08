"""
RAG Agent 工具 - 增强版
"""
import json
from typing import Optional, List, Dict, Any
from langchain_core.tools import tool

from rag.database import vector_store
from rag.retriever import hybrid_retriever
from rag.reranker import reranker
from rag.config import rag_config


@tool
async def search_knowledge_base(
    query: str,
    collection_name: Optional[str] = None,
    top_k: int = 3,
    use_hybrid: bool = True,
    use_rerank: bool = True
) -> str:
    """搜索知识库中的相关内容（增强版）。

    当用户提问的问题可能存在于已上传的文档中时，使用此工具进行检索。

    Args:
        query: 搜索查询（如"如何安装 Python"）
        collection_name: 可选，指定知识库名称（不说则搜索所有知识库）
        top_k: 返回最相关的片段数量（默认3）
        use_hybrid: 是否使用混合检索（向量+关键词），默认开启
        use_rerank: 是否使用重排序，默认开启

    Returns:
        相关文档片段列表（包含内容、来源文件、相似度）
    """
    try:
        collection_id = None
        if collection_name:
            collections = await vector_store.list_collections()
            for col in collections:
                if col['name'] == collection_name:
                    collection_id = col['id']
                    break

        if not collection_id and not collection_name:
            # 全局搜索
            collection_id = None
        elif not collection_id and collection_name:
            return f"知识库 '{collection_name}' 不存在。"

        # 1. 混合检索
        if use_hybrid:
            results = await hybrid_retriever.search(
                query=query,
                collection_id=collection_id,
                top_k=top_k * 2,  # 获取更多用于重排序
                use_hybrid=True
            )
        else:
            results = await vector_store.search(
                query=query,
                collection_id=collection_id,
                top_k=top_k * 2
            )

        if not results:
            return "未找到相关内容。请确保知识库中已有上传的文档。"

        # 2. 重排序
        if use_rerank and len(results) > 1:
            results = await reranker.rerank(query, results, top_k)
        else:
            results = results[:top_k]

        # 格式化输出
        output = f"找到 {len(results)} 条相关文档：\n\n"
        for i, result in enumerate(results, 1):
            score_type = result.get('score_type', 'vector')
            similarity = result.get('similarity', 0)
            source = f"{result.get('filename', '未知')} (片段{result.get('chunk_index', 0)+1})"

            output += f"**【{i}】{source}**\n"
            output += f"   相关度: {similarity:.2%} ({score_type})\n"
            output += f"```\n{result['content'][:500]}"
            if len(result['content']) > 500:
                output += "...（省略）"
            output += "\n```\n\n"

        return output

    except Exception as e:
        return f"检索失败: {str(e)}"


@tool
async def search_knowledge_with_filter(
    query: str,
    file_types: Optional[List[str]] = None,
    filename_contains: Optional[str] = None,
    collection_name: Optional[str] = None,
    top_k: int = 3
) -> str:
    """带过滤条件搜索知识库。

    当需要搜索特定类型或名称的文档时使用。

    Args:
        query: 搜索查询
        file_types: 限定的文件类型，如 ["pdf", "md"]
        filename_contains: 文件名包含的关键词
        collection_name: 知识库名称
        top_k: 返回数量

    Returns:
        过滤后的检索结果
    """
    try:
        # 先执行普通搜索
        if collection_name:
            collections = await vector_store.list_collections()
            collection_id = None
            for col in collections:
                if col['name'] == collection_name:
                    collection_id = col['id']
                    break
            if not collection_id:
                return f"知识库 '{collection_name}' 不存在。"
        else:
            collection_id = None

        results = await vector_store.search(
            query=query,
            collection_id=collection_id,
            top_k=top_k * 3
        )

        if not results:
            return "未找到相关内容。"

        # 应用过滤
        filtered = []
        for r in results:
            # 文件类型过滤
            if file_types and r.get('file_type', '') not in file_types:
                continue
            # 文件名过滤
            if filename_contains and filename_contains.lower() not in r.get('filename', '').lower():
                continue
            filtered.append(r)

        if not filtered:
            return "在过滤条件下未找到相关内容。"

        # 返回结果
        output = f"找到 {len(filtered)} 条匹配结果：\n\n"
        for i, r in enumerate(filtered[:top_k], 1):
            output += f"**【{i}】{r.get('filename', '未知')}** ({r.get('file_type', '').upper()})\n"
            output += f"   相似度: {r.get('similarity', 0):.2%}\n"
            output += f"```\n{r['content'][:300]}...\n```\n\n"

        return output

    except Exception as e:
        return f"搜索失败: {str(e)}"


@tool
async def list_knowledge_collections() -> str:
    """列出所有可用的知识库。

    当需要了解有哪些知识库可用，或用户想查看已上传的文档时调用此工具。

    Returns:
        所有知识库的列表（包含名称、文档数量、片段数量）
    """
    try:
        collections = await vector_store.list_collections()

        if not collections:
            return "当前还没有创建任何知识库。请先创建一个知识库并上传文档。"

        output = f"共有 {len(collections)} 个知识库：\n\n"
        for col in collections:
            output += f"- **{col['name']}**\n"
            output += f"  - 描述: {col.get('description', '无')}\n"
            output += f"  - 文档数: {col.get('document_count', 0)}\n"
            output += f"  - 片段数: {col.get('chunk_count', 0)}\n"
            output += f"  - 创建时间: {col.get('created_at', '未知')[:10]}\n\n"

        return output

    except Exception as e:
        return f"获取知识库列表失败: {str(e)}"


@tool
async def get_collection_stats(collection_name: str) -> str:
    """获取指定知识库的详细统计信息。

    Args:
        collection_name: 知识库名称

    Returns:
        知识库的详细统计信息
    """
    try:
        collections = await vector_store.list_collections()
        collection = None
        for col in collections:
            if col['name'] == collection_name:
                collection = col
                break

        if not collection:
            return f"知识库 '{collection_name}' 不存在。"

        # 获取文档列表
        docs = await vector_store.list_documents(collection['id'])

        # 统计文件类型
        file_types = {}
        for doc in docs:
            ft = doc.get('file_type', 'unknown')
            file_types[ft] = file_types.get(ft, 0) + 1

        output = f"📊 知识库: **{collection_name}**\n\n"
        output += f"- 描述: {collection.get('description', '无')}\n"
        output += f"- 文档总数: {collection.get('document_count', 0)}\n"
        output += f"- 片段总数: {collection.get('chunk_count', 0)}\n"
        output += f"- 创建时间: {collection.get('created_at', '未知')[:19]}\n"
        output += f"- 更新时间: {collection.get('updated_at', '未知')[:19]}\n\n"

        output += "📁 文件类型分布：\n"
        for ft, count in file_types.items():
            output += f"  - {ft.upper()}: {count} 个\n"

        if docs:
            output += "\n📄 最近文档：\n"
            for doc in docs[:5]:
                output += f"  - {doc['filename']} ({doc['chunk_count']} 片段)\n"

        return output

    except Exception as e:
        return f"获取统计失败: {str(e)}"


@tool
async def add_to_knowledge_base(
    content: str,
    collection_name: str,
    source: str = "manual"
) -> str:
    """将重要信息保存到知识库。

    当用户提供重要的信息、笔记或希望保存的内容时使用。

    Args:
        content: 要保存的内容
        collection_name: 目标知识库名称
        source: 来源标记（默认 "manual"）

    Returns:
        保存结果
    """
    try:
        # 查找知识库
        collections = await vector_store.list_collections()
        collection_id = None
        for col in collections:
            if col['name'] == collection_name:
                collection_id = col['id']
                break

        if not collection_id:
            return f"知识库 '{collection_name}' 不存在。请先创建知识库。"

        # 分块
        from rag.text_splitter import text_splitter
        chunks = text_splitter.split_text(content)

        if not chunks:
            return "内容为空，保存失败"

        # 添加到知识库
        result = await vector_store.add_document(
            collection_id=collection_id,
            filename=f"manual_{source}.txt",
            file_type="txt",
            file_path="",
            content=content,
            chunks=chunks
        )

        return f"✅ 内容已保存到知识库 '{collection_name}'，共 {result['chunk_count']} 个片段"

    except Exception as e:
        return f"❌ 保存失败: {str(e)}"


@tool
async def batch_add_documents(
    collection_name: str,
    contents: List[Dict[str, str]]
) -> str:
    """批量添加文档到知识库。

    当需要一次性添加多条内容时使用。

    Args:
        collection_name: 目标知识库名称
        contents: 内容列表 [{"filename": "x.txt", "content": "..."}, ...]

    Returns:
        批量添加结果
    """
    try:
        # 查找知识库
        collections = await vector_store.list_collections()
        collection_id = None
        for col in collections:
            if col['name'] == collection_name:
                collection_id = col['id']
                break

        if not collection_id:
            return f"知识库 '{collection_name}' 不存在。请先创建知识库。"

        from rag.text_splitter import text_splitter

        total_chunks = 0
        for item in contents:
            filename = item.get('filename', f'batch_{i}.txt')
            content = item.get('content', '')

            if not content:
                continue

            chunks = text_splitter.split_text(content)
            if not chunks:
                continue

            await vector_store.add_document(
                collection_id=collection_id,
                filename=filename,
                file_type="txt",
                file_path="",
                content=content,
                chunks=chunks
            )
            total_chunks += len(chunks)

        return f"✅ 批量添加完成，共 {len(contents)} 个文档，{total_chunks} 个片段"

    except Exception as e:
        return f"❌ 批量添加失败: {str(e)}"


# 导出工具列表
RAG_TOOLS_V2 = [
    search_knowledge_base,
    search_knowledge_with_filter,
    list_knowledge_collections,
    get_collection_stats,
    add_to_knowledge_base,
    batch_add_documents
]

# 保持向后兼容
RAG_TOOLS = RAG_TOOLS_V2