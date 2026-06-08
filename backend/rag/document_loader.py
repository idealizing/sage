"""
文档加载器 - 支持多种格式
"""
import os
from pathlib import Path
from typing import Optional

# PDF
from pypdf import PdfReader

# Word
from docx import Document

# PPT
from pptx import Presentation


class DocumentLoader:
    """文档加载器"""

    SUPPORTED_TYPES = {
        "pdf": "load_pdf",
        "docx": "load_docx",
        "pptx": "load_pptx",
        "ppt": "load_pptx",
        "md": "load_text",
        "txt": "load_text"
    }

    @classmethod
    async def load(cls, file_path: str) -> str:
        """加载文档并提取文本"""
        ext = Path(file_path).suffix.lower().lstrip(".")

        if ext not in cls.SUPPORTED_TYPES:
            raise ValueError(f"不支持的文件类型: {ext}")

        method = cls.SUPPORTED_TYPES[ext]
        return await getattr(cls, method)(file_path)

    @classmethod
    async def load_pdf(cls, file_path: str) -> str:
        """加载 PDF"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            reader = PdfReader(file_path)
            texts = []
            for page in reader.pages:
                text = page.extract_text()
                if text:
                    texts.append(text)
            return "\n\n".join(texts)

        return await loop.run_in_executor(None, _extract)

    @classmethod
    async def load_docx(cls, file_path: str) -> str:
        """加载 Word 文档"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            doc = Document(file_path)
            texts = []
            for para in doc.paragraphs:
                if para.text.strip():
                    texts.append(para.text)
            return "\n\n".join(texts)

        return await loop.run_in_executor(None, _extract)

    @classmethod
    async def load_pptx(cls, file_path: str) -> str:
        """加载 PPT"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            prs = Presentation(file_path)
            texts = []
            for slide in prs.slides:
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        texts.append(shape.text)
            return "\n\n".join(texts)

        return await loop.run_in_executor(None, _extract)

    @classmethod
    async def load_text(cls, file_path: str) -> str:
        """加载文本文件（MD/TXT）"""
        loop = __import__('asyncio').get_event_loop()

        def _read():
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()

        return await loop.run_in_executor(None, _read)

    @classmethod
    def get_file_type(cls, filename: str) -> str:
        """获取文件类型"""
        ext = Path(filename).suffix.lower().lstrip(".")
        return ext if ext in cls.SUPPORTED_TYPES else "unknown"


document_loader = DocumentLoader()