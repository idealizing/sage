"""
文档加载器 - 支持多种格式
"""
import os
import json
import csv
from pathlib import Path
from typing import Optional, List
from io import StringIO

# PDF
from pypdf import PdfReader

# Word
from docx import Document

# PPT
from pptx import Presentation

# HTML
from bs4 import BeautifulSoup


class DocumentLoader:
    """文档加载器"""

    SUPPORTED_TYPES = {
        # 原有格式
        "pdf": "load_pdf",
        "docx": "load_docx",
        "doc": "load_docx",
        "pptx": "load_pptx",
        "ppt": "load_pptx",
        "md": "load_text",
        "markdown": "load_text",
        "txt": "load_text",
        # 新增格式
        "html": "load_html",
        "htm": "load_html",
        "csv": "load_csv",
        "json": "load_json",
        "xlsx": "load_excel",
        "xls": "load_excel",
    }

    @classmethod
    async def load(cls, file_path: str) -> str:
        """加载文档并提取文本"""
        ext = Path(file_path).suffix.lower().lstrip(".")

        if ext not in cls.SUPPORTED_TYPES:
            raise ValueError(f"不支持的文件类型: {ext}. 支持的类型: {', '.join(cls.SUPPORTED_TYPES.keys())}")

        method = cls.SUPPORTED_TYPES[ext]
        return await getattr(cls, method)(file_path)

    @classmethod
    async def load_pdf(cls, file_path: str) -> str:
        """加载 PDF"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            reader = PdfReader(file_path)
            texts = []
            for i, page in enumerate(reader.pages):
                text = page.extract_text()
                if text:
                    texts.append(f"[页面 {i+1}]\n{text}")
            return "\n\n".join(texts)

        return await loop.run_in_executor(None, _extract)

    @classmethod
    async def load_docx(cls, file_path: str) -> str:
        """加载 Word 文档"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            doc = Document(file_path)
            texts = []

            # 提取段落
            for para in doc.paragraphs:
                if para.text.strip():
                    texts.append(para.text)

            # 提取表格
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join([cell.text.strip() for cell in row.cells])
                    if row_text:
                        texts.append(row_text)

            return "\n\n".join(texts)

        return await loop.run_in_executor(None, _extract)

    @classmethod
    async def load_pptx(cls, file_path: str) -> str:
        """加载 PPT"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            prs = Presentation(file_path)
            texts = []

            for i, slide in enumerate(prs.slides):
                slide_texts = []
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_texts.append(shape.text.strip())
                if slide_texts:
                    texts.append(f"[幻灯片 {i+1}]\n" + "\n".join(slide_texts))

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
    async def load_html(cls, file_path: str) -> str:
        """加载 HTML 文件"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            with open(file_path, "r", encoding="utf-8") as f:
                html_content = f.read()

            soup = BeautifulSoup(html_content, "lxml")

            # 移除脚本和样式
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()

            # 获取文本
            text = soup.get_text(separator="\n")

            # 清理多余空白
            lines = [line.strip() for line in text.split("\n")]
            text = "\n".join([line for line in lines if line])

            return text

        return await loop.run_in_executor(None, _extract)

    @classmethod
    async def load_csv(cls, file_path: str) -> str:
        """加载 CSV 文件"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            texts = []
            with open(file_path, "r", encoding="utf-8") as f:
                reader = csv.reader(f)
                headers = next(reader, None)

                if headers:
                    texts.append("列: " + " | ".join(headers))

                for i, row in enumerate(reader):
                    if row:
                        row_text = " | ".join([cell.strip() for cell in row])
                        texts.append(f"行 {i+1}: {row_text}")

            return "\n".join(texts)

        return await loop.run_in_executor(None, _extract)

    @classmethod
    async def load_json(cls, file_path: str) -> str:
        """加载 JSON 文件"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            return cls._flatten_json(data, indent=0)

        @staticmethod
        def _flatten_json(obj, indent: int = 0, prefix: str = "") -> str:
            """将 JSON 展平为可读文本"""
            lines = []
            indent_str = "  " * indent

            if isinstance(obj, dict):
                for key, value in obj.items():
                    new_prefix = f"{prefix}{key}" if prefix else key
                    if isinstance(value, (dict, list)):
                        lines.append(f"{indent_str}{key}:")
                        lines.append(DocumentLoader._flatten_json(value, indent + 1, new_prefix + "."))
                    else:
                        lines.append(f"{indent_str}{key}: {value}")

            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    if isinstance(item, (dict, list)):
                        lines.append(DocumentLoader._flatten_json(item, indent, f"{prefix}[{i}]"))
                    else:
                        lines.append(f"{indent_str}[{i}]: {item}")

            else:
                lines.append(f"{indent_str}{obj}")

            return "\n".join(lines)

        return await loop.run_in_executor(None, _extract)

    @classmethod
    async def load_excel(cls, file_path: str) -> str:
        """加载 Excel 文件"""
        loop = __import__('asyncio').get_event_loop()

        def _extract():
            import pandas as pd

            texts = []

            # 读取所有工作表
            excel_file = pd.ExcelFile(file_path)
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(excel_file, sheet_name=sheet_name)

                texts.append(f"[工作表: {sheet_name}]")

                # 添加表头
                if not df.empty:
                    headers = " | ".join([str(col) for col in df.columns])
                    texts.append(f"列: {headers}")

                # 添加数据行
                for i, row in df.iterrows():
                    row_text = " | ".join([str(cell) if pd.notna(cell) else "" for cell in row])
                    texts.append(f"行 {i+1}: {row_text}")

                texts.append("")  # 工作表间隔

            return "\n".join(texts)

        return await loop.run_in_executor(None, _extract)

    @classmethod
    def get_file_type(cls, filename: str) -> str:
        """获取文件类型"""
        ext = Path(filename).suffix.lower().lstrip(".")
        return ext if ext in cls.SUPPORTED_TYPES else "unknown"

    @classmethod
    def get_supported_types(cls) -> List[str]:
        """获取支持的文件类型列表"""
        return list(cls.SUPPORTED_TYPES.keys())


document_loader = DocumentLoader()