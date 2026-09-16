"""Authenticated upload transport for chat images."""

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from sage.integrations.storage import cos_storage
from sage.modules.auth import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()
MAX_SIZE = 50 * 1024 * 1024
ALLOWED_IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp", "image/gif"})


@router.post("/upload")
async def handle_oss_upload(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
) -> dict[str, object]:
    filename = (file.filename or "image.jpg").strip()
    content_type = file.content_type or ""
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail="仅支持 JPEG、PNG、WebP 或 GIF 图片")
    content = await file.read(MAX_SIZE + 1)
    if not content:
        raise HTTPException(status_code=400, detail="图片为空")
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=413, detail="文件太大了，请上传 50MB 以内的图片")

    try:
        url = await cos_storage.upload_image(
            content,
            user_id=str(current_user["id"]),
            content_type=content_type,
        )
        return {
            "status": "success",
            "data": {
                "url": url,
                "filename": filename,
            },
        }
    except Exception as exc:
        logger.exception("Upload to COS failed")
        raise HTTPException(status_code=502, detail="上传至 COS 失败") from exc
