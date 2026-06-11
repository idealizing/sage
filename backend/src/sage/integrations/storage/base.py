"""Object storage interface"""
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional, Protocol


class ObjectStorage(Protocol):
    """Object storage protocol"""

    async def upload_stream(
        self,
        data: AsyncIterator[bytes],
        key: str,
        content_type: Optional[str] = None
    ) -> str:
        """Upload data stream to storage, return the key"""
        ...

    async def download_stream(self, key: str) -> AsyncIterator[bytes]:
        """Download data stream from storage"""
        ...

    async def delete(self, key: str) -> bool:
        """Delete object by key"""
        ...

    async def exists(self, key: str) -> bool:
        """Check if object exists"""
        ...

    async def create_presigned_download_url(
        self, key: str, expires_seconds: int = 3600
    ) -> str:
        """Create presigned URL for download"""
        ...