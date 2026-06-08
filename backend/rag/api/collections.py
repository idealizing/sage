"""
知识库管理 API
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from rag.database import vector_store
from rag.storage import file_storage

router = APIRouter()


class CreateCollectionRequest(BaseModel):
    name: str
    description: str = ""


class CollectionResponse(BaseModel):
    id: str
    name: str
    description: Optional[str]
    document_count: int = 0
    chunk_count: int = 0
    created_at: Optional[str]
    updated_at: Optional[str]


@router.get("", response_model=List[CollectionResponse])
async def list_collections():
    """列出所有知识库"""
    collections = await vector_store.list_collections()
    return collections


@router.post("", response_model=CollectionResponse)
async def create_collection(request: CreateCollectionRequest):
    """创建知识库"""
    # 检查名称是否已存在
    existing = await vector_store.list_collections()
    for col in existing:
        if col["name"] == request.name:
            raise HTTPException(status_code=400, detail="知识库名称已存在")

    result = await vector_store.create_collection(
        name=request.name,
        description=request.description
    )
    return {
        **result,
        "document_count": 0,
        "chunk_count": 0
    }


@router.get("/{collection_id}", response_model=CollectionResponse)
async def get_collection(collection_id: str):
    """获取知识库详情"""
    result = await vector_store.get_collection(collection_id)
    if not result:
        raise HTTPException(status_code=404, detail="知识库不存在")

    # 获取统计信息
    docs = await vector_store.list_documents(collection_id)
    total_chunks = sum(d.get("chunk_count", 0) for d in docs)

    return {
        **result,
        "document_count": len(docs),
        "chunk_count": total_chunks
    }


@router.delete("/{collection_id}")
async def delete_collection(collection_id: str):
    """删除知识库"""
    # 检查是否存在
    collection = await vector_store.get_collection(collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="知识库不存在")

    # 删除文件
    file_storage.delete_collection_files(collection_id)

    # 删除数据库记录（级联删除文档和向量）
    await vector_store.delete_collection(collection_id)

    return {"message": "知识库已删除"}