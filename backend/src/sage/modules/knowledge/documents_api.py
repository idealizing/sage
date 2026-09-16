"""HTTP transport for personal knowledge documents."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel

from sage.modules.auth import get_current_user
from sage.modules.knowledge.services.document_service import (
    DocumentStorageError,
    DuplicateDocument,
    document_service,
)
from sage.modules.knowledge.services.knowledge_service import (
    DocumentInfo,
    ResourceNotFound,
    knowledge_service,
)
from sage.modules.knowledge.services.principal import Principal

router = APIRouter(prefix="/knowledge", tags=["personal-knowledge"])

ALLOWED_EXTENSIONS = frozenset({"pdf", "docx", "pptx", "txt", "md", "markdown"})
MAX_FILE_SIZE = 50 * 1024 * 1024


class KnowledgeSummary(BaseModel):
    total_documents: int
    ready_documents: int
    processing_documents: int
    failed_documents: int
    total_chunks: int
    total_size_bytes: int


class DocumentResponse(BaseModel):
    id: str
    filename: str
    file_type: str
    mime_type: str | None
    file_size: int
    status: str
    current_revision_id: str | None
    created_at: datetime
    updated_at: datetime
    page_count: int | None = None
    chunk_count: int = 0
    job_status: str | None = None
    job_progress: int | None = None
    error_message: str | None = None


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int


class UploadResponse(BaseModel):
    document_id: str
    job_id: str
    status: str


class ReindexResponse(BaseModel):
    document_id: str
    revision_id: str
    job_id: str


class DownloadUrlResponse(BaseModel):
    url: str
    expires_in: int = 3600


def _file_type(filename: str) -> str:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    return "md" if extension == "markdown" else extension


def _document_response(document: DocumentInfo) -> DocumentResponse:
    return DocumentResponse(**asdict(document))


@router.get("/summary", response_model=KnowledgeSummary)
async def get_summary(current_user: dict = Depends(get_current_user)) -> KnowledgeSummary:
    return KnowledgeSummary(**asdict(await document_service.summary(str(current_user["id"]))))


@router.get("/documents", response_model=DocumentListResponse)
async def list_documents(
    search: str | None = Query(None, max_length=200),
    document_status: str | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
) -> DocumentListResponse:
    result = await document_service.list(
        str(current_user["id"]),
        search=search,
        status=document_status,
        page=page,
        page_size=page_size,
    )
    return DocumentListResponse(
        items=[_document_response(document) for document in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
    )


@router.post("/documents", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
) -> UploadResponse:
    filename = (file.filename or "").strip()
    file_type = _file_type(filename)
    if file_type not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"仅支持: {', '.join(sorted(ALLOWED_EXTENSIONS))}")
    content = await file.read(MAX_FILE_SIZE + 1)
    if not content:
        raise HTTPException(400, "文件为空")
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "文件不能超过 50 MB")
    try:
        result = await document_service.upload(
            str(current_user["id"]),
            filename=filename,
            file_type=file_type,
            mime_type=file.content_type,
            content=content,
        )
    except DuplicateDocument as exc:
        raise HTTPException(409, "相同内容的文档已存在") from exc
    except DocumentStorageError as exc:
        raise HTTPException(502, "文件存储失败") from exc
    return UploadResponse(**asdict(result))


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: str,
    current_user: dict = Depends(get_current_user),
) -> DocumentResponse:
    try:
        document = await knowledge_service.get_document(
            document_id,
            principal=Principal.user(str(current_user["id"])),
        )
    except ResourceNotFound as exc:
        raise HTTPException(404, "文档不存在") from exc
    return _document_response(document)


@router.delete("/documents/{document_id}", status_code=status.HTTP_202_ACCEPTED)
async def delete_document(
    document_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict[str, str]:
    try:
        return asdict(await document_service.delete(str(current_user["id"]), document_id))
    except ResourceNotFound as exc:
        raise HTTPException(404, "文档不存在") from exc


@router.post(
    "/documents/{document_id}/reindex",
    response_model=ReindexResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reindex_document(
    document_id: str,
    current_user: dict = Depends(get_current_user),
) -> ReindexResponse:
    try:
        result = await document_service.reindex(str(current_user["id"]), document_id)
    except ResourceNotFound as exc:
        raise HTTPException(404, "文档不存在") from exc
    return ReindexResponse(**asdict(result))


@router.get("/documents/{document_id}/download-url", response_model=DownloadUrlResponse)
async def get_download_url(
    document_id: str,
    current_user: dict = Depends(get_current_user),
) -> DownloadUrlResponse:
    try:
        url = await knowledge_service.get_download_url(
            document_id,
            principal=Principal.user(str(current_user["id"])),
        )
    except ResourceNotFound as exc:
        raise HTTPException(404, "文档不存在") from exc
    return DownloadUrlResponse(url=url)
