"""RAG API 模块"""
from fastapi import APIRouter
from rag.api import collections, documents, search

router = APIRouter(prefix="/rag", tags=["RAG"])

# 知识库管理
router.include_router(collections.router, prefix="/collections", tags=["知识库"])

# 文档管理 - 挂载到 /collections 下
router.include_router(documents.router, prefix="", tags=["文档"])

# 检索
router.include_router(search.router, prefix="/search", tags=["检索"])