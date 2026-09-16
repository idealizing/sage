"""Tencent COS storage adapter for personal knowledge documents."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from datetime import datetime, timezone

from qcloud_cos import CosConfig, CosS3Client

from sage.core.settings import settings

logger = logging.getLogger(__name__)


class COSObjectStorage:
    """Small async facade over the synchronous Tencent COS SDK."""

    def __init__(self) -> None:
        self.secret_id = settings.cos_secret_id
        self.secret_key = settings.cos_secret_key
        self.region = settings.cos_region
        self.bucket = settings.cos_bucket
        self.prefix = settings.cos_rag_prefix.strip().strip("/")
        if not all((self.secret_id, self.secret_key, self.region, self.bucket, self.prefix)):
            raise ValueError("COS environment variables are not configured")
        self.client = CosS3Client(CosConfig(
            Region=self.region,
            SecretId=self.secret_id,
            SecretKey=self.secret_key,
        ))

    def _generate_storage_key(
        self,
        user_id: str,
        document_id: str,
        sha256: str,
        filename: str,
    ) -> str:
        safe_filename = filename.replace("/", "_").replace("\\", "_")
        return f"{self.prefix}/{user_id}/{document_id}/{sha256}/{safe_filename}"

    async def upload_bytes(
        self,
        data: bytes,
        user_id: str,
        document_id: str,
        sha256: str,
        filename: str,
        content_type: str | None = None,
    ) -> str:
        if hashlib.sha256(data).hexdigest() != sha256:
            raise ValueError("SHA256 mismatch before COS upload")
        key = self._generate_storage_key(user_id, document_id, sha256, filename)
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Body=data,
            Key=key,
            ContentType=content_type or self._guess_content_type(filename),
        )
        return key

    async def upload_image(
        self,
        data: bytes,
        *,
        user_id: str,
        content_type: str,
    ) -> str:
        extension = {
            "image/jpeg": "jpg",
            "image/png": "png",
            "image/webp": "webp",
            "image/gif": "gif",
        }.get(content_type)
        if extension is None:
            raise ValueError("unsupported image content type")
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        key = f"uploads/{user_id}/{month}/{uuid.uuid4().hex}.{extension}"
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Body=data,
            Key=key,
            ContentType=content_type,
        )
        return await self.create_presigned_download_url(key, expires_seconds=600)

    async def download_bytes(self, key: str) -> bytes:
        def download() -> bytes:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            return response["Body"].get_raw_stream().read()

        return await asyncio.to_thread(download)

    async def delete(self, key: str) -> bool:
        try:
            await asyncio.to_thread(
                self.client.delete_object,
                Bucket=self.bucket,
                Key=key,
            )
            return True
        except Exception:
            logger.exception("COS object deletion failed", extra={"storage_key": key})
            return False

    async def create_presigned_download_url(
        self,
        key: str,
        expires_seconds: int = 3600,
    ) -> str:
        return await asyncio.to_thread(
            self.client.get_presigned_url,
            Method="GET",
            Bucket=self.bucket,
            Key=key,
            Expired=expires_seconds,
        )

    @staticmethod
    def _guess_content_type(filename: str) -> str:
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        return {
            "pdf": "application/pdf",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "md": "text/markdown",
            "markdown": "text/markdown",
            "txt": "text/plain",
        }.get(extension, "application/octet-stream")


cos_storage = COSObjectStorage()
