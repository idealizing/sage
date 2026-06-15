import logging
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from sage.integrations.oss.service import oss_service
from sage.modules.auth import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter()

# 建议路径改为 /upload，因为前缀通常已经包含 oss 了
@router.post("/upload")
async def handle_oss_upload(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user)
):
    # 1. 基础安全检查：比如限制文件超过 50MB
    # file.size 只有在较新版本的 FastAPI/Starlette 中可用
    MAX_SIZE = 50 * 1024 * 1024  # 50MB
    
    # 2. 异步读取内容
    content = await file.read()
    
    if len(content) > MAX_SIZE:
        raise HTTPException(status_code=413, detail="文件太大了，请上传 50MB 以内的图片")
    
    # 3. 调用 Service 逻辑
    try:
        # 传入内容和原始文件名
        url = await oss_service.upload_image(content, file.filename)
        
        return {
            "status": "success",
            "data": {
                "url": url,
                "filename": file.filename
            }
        }
    except Exception as e:
        logger.exception("Upload to COS failed")
        raise HTTPException(status_code=500, detail=f"上传至 COS 失败: {str(e)}")