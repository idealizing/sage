"""
知识库管理 API
"""
import os
from pathlib import Path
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


class RAGStatsResponse(BaseModel):
    total_collections: int
    total_documents: int
    total_chunks: int
    storage_size_mb: float
    file_type_distribution: dict


@router.get("", response_model=List[CollectionResponse])
async def list_collections():
    """列出所有知识库"""
    collections = await vector_store.list_collections()
    return collections


@router.get("/stats", response_model=RAGStatsResponse)
async def get_rag_stats():
    """获取 RAG 系统全局统计"""
    from db.connection import pool

    async with pool.connection() as conn:
        # 统计知识库数
        result = await conn.execute("SELECT COUNT(*) FROM rag_collections")
        total_collections = (await result.fetchone())[0]

        # 统计文档数
        result = await conn.execute("SELECT COUNT(*) FROM rag_documents")
        total_documents = (await result.fetchone())[0]

        # 统计片段数
        result = await conn.execute("SELECT COUNT(*) FROM rag_chunks")
        total_chunks = (await result.fetchone())[0]

        # 统计文件类型分布
        result = await conn.execute("""
            SELECT file_type, COUNT(*) as count
            FROM rag_documents
            GROUP BY file_type
        """)
        file_type_rows = await result.fetchall()
        file_type_distribution = {row[0]: row[1] for row in file_type_rows}

    # 计算存储大小
    storage_dir = Path(__file__).parent.parent / "storage"
    storage_size_mb = 0.0
    if storage_dir.exists():
        for f in storage_dir.rglob("*"):
            if f.is_file():
                storage_size_mb += f.stat().st_size / (1024 * 1024)

    return {
        "total_collections": total_collections,
        "total_documents": total_documents,
        "total_chunks": total_chunks,
        "storage_size_mb": round(storage_size_mb, 2),
        "file_type_distribution": file_type_distribution
    }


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