"""
文档管理 API
"""
import os
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse
from typing import List, Optional
from pydantic import BaseModel
from rag.database import vector_store
from rag.storage import file_storage
from rag.document_loader import document_loader
from rag.text_splitter import text_splitter

router = APIRouter()


class DocumentResponse(BaseModel):
    id: str
    collection_id: str
    filename: str
    file_type: str
    chunk_count: int
    created_at: Optional[str]


@router.post("/collections/{collection_id}/documents")
async def upload_document(
    collection_id: str,
    file: UploadFile = File(...)
):
    """上传文档到知识库"""
    # 检查知识库是否存在
    collection = await vector_store.get_collection(collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="知识库不存在")

    # 检查文件类型
    file_type = document_loader.get_file_type(file.filename)
    if file_type == "unknown":
        raise HTTPException(
            status_code=400,
            detail="不支持的文件类型。支持: pdf, docx, pptx, md, txt"
        )

    try:
        # 保存文件到本地存储
        file_path = await file_storage.save_file(file, collection_id)

        # 提取文本内容
        print(f"📄 正在提取文档内容: {file.filename}")
        content = await document_loader.load(file_path)

        if not content or not content.strip():
            raise HTTPException(status_code=400, detail="文档内容为空")

        # 文本分块
        print(f"✂️  正在分块文本...")
        chunks = text_splitter.split_text(content)

        if not chunks:
            raise HTTPException(status_code=400, detail="文档分块失败")

        # 存储到向量数据库
        print(f"💾 正在存储到向量数据库...")
        result = await vector_store.add_document(
            collection_id=collection_id,
            filename=file.filename,
            file_type=file_type,
            file_path=file_path,
            content=content,
            chunks=chunks
        )

        return {
            "message": "文档上传成功",
            "document": result
        }

    except Exception as e:
        # 清理已上传的文件
        print(f"❌ 文档处理失败: {e}")
        raise HTTPException(status_code=500, detail=f"文档处理失败: {str(e)}")


@router.get("/collections/{collection_id}/documents", response_model=List[DocumentResponse])
async def list_documents(collection_id: str):
    """列出知识库中的文档"""
    # 检查知识库是否存在
    collection = await vector_store.get_collection(collection_id)
    if not collection:
        raise HTTPException(status_code=404, detail="知识库不存在")

    documents = await vector_store.list_documents(collection_id)
    return documents


@router.get("/documents/{document_id}")
async def get_document(document_id: str):
    """获取文档详情"""
    document = await vector_store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")

    return document


@router.delete("/documents/{document_id}")
async def delete_document(document_id: str):
    """删除文档"""
    # 获取文档信息
    document = await vector_store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")

    # 删除物理文件
    file_storage.delete_file(document["file_path"])

    # 删除数据库记录
    await vector_store.delete_document(document_id)

    return {"message": "文档已删除"}


@router.get("/documents/{document_id}/content")
async def get_document_content(document_id: str):
    """获取文档原始内容"""
    document = await vector_store.get_document(document_id)
    if not document:
        raise HTTPException(status_code=404, detail="文档不存在")

    if not document.get("content"):
        raise HTTPException(status_code=404, detail="文档内容不存在")

    return {"content": document["content"]}