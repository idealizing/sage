"""
检索 API
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from rag.database import vector_store
from rag.config import rag_config

router = APIRouter()


class SearchRequest(BaseModel):
    query: str
    collection_id: Optional[str] = None
    collection_name: Optional[str] = None
    top_k: Optional[int] = 5


class SearchResult(BaseModel):
    content: str
    filename: str
    file_type: str
    chunk_index: int
    similarity: float
    metadata: dict


@router.post("")
async def search_knowledge(request: SearchRequest):
    """语义检索知识库"""
    # 验证查询
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="查询不能为空")

    # 设置默认 top_k
    top_k = request.top_k or rag_config.DEFAULT_TOP_K

    try:
        # 按名称搜索
        if request.collection_name:
            results = await vector_store.search_by_collection_name(
                query=request.query,
                collection_name=request.collection_name,
                top_k=top_k
            )
        else:
            # 按 ID 搜索或全局搜索
            results = await vector_store.search(
                query=request.query,
                collection_id=request.collection_id,
                top_k=top_k
            )

        return {
            "query": request.query,
            "results": results,
            "total": len(results)
        }

    except Exception as e:
        print(f"检索失败: {e}")
        raise HTTPException(status_code=500, detail=f"检索失败: {str(e)}")


@router.get("/collections/{collection_id}/search")
async def search_in_collection(
    collection_id: str,
    q: str,
    top_k: int = 5
):
    """在指定知识库中检索"""
    # 检查知识库是否存在
    collection = await vector_store.get_collection(collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="知识库不存在")

    results = await vector_store.search(
        query=q,
        collection_id=collection_id,
        top_k=top_k
    )

    return {
        "query": q,
        "collection_id": collection_id,
        "collection_name": collection["name"],
        "results": results,
        "total": len(results)
    }