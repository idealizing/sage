"""COS Object Storage for RAG documents"""
import hashlib
import uuid
import os
from typing import AsyncIterator, Optional
from datetime import datetime

from qcloud_cos import CosConfig, CosS3Client
from dotenv import load_dotenv

load_dotenv()


class COSObjectStorage:
    """Tencent COS object storage for RAG documents"""

    def __init__(self):
        self.secret_id = os.getenv("COS_SECRET_ID")
        self.secret_key = os.getenv("COS_SECRET_KEY")
        self.region = os.getenv("COS_REGION")
        self.bucket = os.getenv("COS_BUCKET_NAME") or os.getenv("COS_BUCKET")
        self.prefix = os.getenv("COS_RAG_PREFIX", "rag")

        if not all([self.secret_id, self.secret_key, self.region, self.bucket]):
            raise ValueError("COS environment variables not configured")

        config = CosConfig(
            Region=self.region,
            SecretId=self.secret_id,
            SecretKey=self.secret_key
        )
        self.client = CosS3Client(config)

    def _generate_storage_key(
        self,
        workspace_id: str,
        knowledge_base_id: str,
        document_id: str,
        sha256: str,
        filename: str
    ) -> str:
        """Generate storage key in format: rag/{workspace_id}/{kb_id}/{doc_id}/{sha256}/{filename}"""
        safe_filename = filename.replace("/", "_").replace("\\", "_")
        return f"{self.prefix}/{workspace_id}/{knowledge_base_id}/{document_id}/{sha256[:16]}/{safe_filename}"

    async def upload_stream(
        self,
        data: AsyncIterator[bytes],
        workspace_id: str,
        knowledge_base_id: str,
        document_id: str,
        sha256: str,
        filename: str,
        content_type: Optional[str] = None
    ) -> str:
        """Upload stream to COS and return storage key"""
        key = self._generate_storage_key(
            workspace_id, knowledge_base_id, document_id, sha256, filename
        )

        # Collect data and compute hash
        chunks = []
        hasher = hashlib.sha256()

        async for chunk in data:
            chunks.append(chunk)
            hasher.update(chunk)

        full_data = b"".join(chunks)

        # Verify hash matches
        computed_hash = hasher.hexdigest()
        if computed_hash != sha256:
            raise ValueError(f"SHA256 mismatch: expected {sha256}, got {computed_hash}")

        # Determine content type
        if not content_type:
            content_type = self._guess_content_type(filename)

        # Upload
        self.client.put_object(
            Bucket=self.bucket,
            Body=full_data,
            Key=key,
            ContentType=content_type
        )

        return key

    async def upload_bytes(
        self,
        data: bytes,
        workspace_id: str,
        knowledge_base_id: str,
        document_id: str,
        sha256: str,
        filename: str,
        content_type: Optional[str] = None
    ) -> str:
        """Upload bytes to COS (for smaller files)"""
        # Verify hash
        computed_hash = hashlib.sha256(data).hexdigest()
        if computed_hash != sha256:
            raise ValueError(f"SHA256 mismatch: expected {sha256}, got {computed_hash}")

        key = self._generate_storage_key(
            workspace_id, knowledge_base_id, document_id, sha256, filename
        )

        if not content_type:
            content_type = self._guess_content_type(filename)

        self.client.put_object(
            Bucket=self.bucket,
            Body=data,
            Key=key,
            ContentType=content_type
        )

        return key

    async def download_stream(self, key: str) -> AsyncIterator[bytes]:
        """Download stream from COS"""
        response = self.client.get_object(
            Bucket=self.bucket,
            Key=key
        )

        for chunk in response["Body"].get_stream(chunk_size=8192):
            yield chunk

    async def download_bytes(self, key: str) -> bytes:
        """Download entire file as bytes"""
        response = self.client.get_object(
            Bucket=self.bucket,
            Key=key
        )
        return response["Body"].get_raw_stream().read()

    async def delete(self, key: str) -> bool:
        """Delete object from COS"""
        try:
            self.client.delete_object(
                Bucket=self.bucket,
                Key=key
            )
            return True
        except Exception:
            return False

    async def exists(self, key: str) -> bool:
        """Check if object exists"""
        try:
            self.client.head_object(
                Bucket=self.bucket,
                Key=key
            )
            return True
        except Exception:
            return False

    async def create_presigned_download_url(
        self, key: str, expires_seconds: int = 3600
    ) -> str:
        """Create presigned URL for download"""
        return self.client.get_presigned_url(
            Method='GET',
            Bucket=self.bucket,
            Key=key,
            Expired=expires_seconds
        )

    def _guess_content_type(self, filename: str) -> str:
        """Guess content type from filename"""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        mime_types = {
            "pdf": "application/pdf",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "doc": "application/msword",
            "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "ppt": "application/vnd.ms-powerpoint",
            "md": "text/markdown",
            "txt": "text/plain",
            "html": "text/html",
            "htm": "text/html",
            "csv": "text/csv",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xls": "application/vnd.ms-excel",
            "json": "application/json",
        }
        return mime_types.get(ext, "application/octet-stream")


# Singleton instance
cos_storage = COSObjectStorage()