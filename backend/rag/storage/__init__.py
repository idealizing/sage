"""RAG storage module"""
from rag.storage.base import ObjectStorage
from rag.storage.cos import cos_storage

# For backwards compatibility with old code
import os
import shutil
import uuid
from pathlib import Path
from typing import Optional
from fastapi import UploadFile
from rag.config import rag_config


class FileStorage:
    """文件存储类"""

    def __init__(self, storage_dir: Path = None):
        self.storage_dir = storage_dir or rag_config.STORAGE_DIR
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    async def save_file(
        self,
        file: UploadFile,
        collection_id: str
    ) -> str:
        """保存上传的文件"""
        file.file.seek(0, 2)
        file_size = file.file.tell()
        file.file.seek(0)

        if file_size > rag_config.MAX_FILE_SIZE:
            raise ValueError(
                f"文件大小超过限制: {file_size / 1024 / 1024:.1f}MB > "
                f"{rag_config.MAX_FILE_SIZE / 1024 / 1024:.0f}MB"
            )

        collection_dir = self.storage_dir / collection_id
        collection_dir.mkdir(parents=True, exist_ok=True)

        ext = Path(file.filename).suffix.lower()
        unique_filename = f"{uuid.uuid4()}{ext}"
        file_path = collection_dir / unique_filename

        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)

        return str(file_path)

    def delete_file(self, file_path: str) -> bool:
        """删除文件"""
        try:
            path = Path(file_path)
            if path.exists() and path.is_file():
                path.unlink()
                return True
            return False
        except Exception as e:
            print(f"删除文件失败: {e}")
            return False

    def delete_collection_files(self, collection_id: str) -> bool:
        """删除知识库的所有文件"""
        try:
            collection_dir = self.storage_dir / collection_id
            if collection_dir.exists():
                shutil.rmtree(collection_dir)
            return True
        except Exception as e:
            print(f"删除知识库文件失败: {e}")
            return False


file_storage = FileStorage()

__all__ = ["ObjectStorage", "cos_storage", "file_storage"]