"""Document parser service"""
import io
from typing import AsyncIterator, List, Dict, Any, Optional
from dataclasses import dataclass
import hashlib

from PyPDF2 import PdfReader
from docx import Document as DocxDocument
from pptx import Presentation


@dataclass
class ParsedSection:
    """Parsed document section"""
    section_index: int
    section_type: str  # heading/paragraph/table/list/code/page
    title: Optional[str]
    content: str
    page_start: int
    page_end: int
    section_path: List[str]
    extra_metadata: Dict[str, Any]


@dataclass
class ParseResult:
    """Document parse result"""
    revision_id: str
    page_count: int
    sections: List[ParsedSection]
    parser_version: str = "1.0"


class DocumentParser:
    """Document parser for various file types"""

    def __init__(self):
        self.parser_version = "1.0"

    async def parse(
        self,
        file_content: bytes,
        file_type: str,
        revision_id: str
    ) -> ParseResult:
        """Parse document based on file type"""
        parsers = {
            "pdf": self._parse_pdf,
            "docx": self._parse_docx,
            "doc": self._parse_docx,
            "pptx": self._parse_pptx,
            "ppt": self._parse_pptx,
            "md": self._parse_markdown,
            "txt": self._parse_text,
            "html": self._parse_html,
            "htm": self._parse_html,
            "csv": self._parse_csv,
            "xlsx": self._parse_excel,
            "xls": self._parse_excel,
            "json": self._parse_json,
        }

        parser = parsers.get(file_type.lower())
        if not parser:
            raise ValueError(f"Unsupported file type: {file_type}")

        return await parser(file_content, revision_id)

    async def _parse_pdf(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse PDF document"""
        sections = []
        section_index = 0

        pdf_file = io.BytesIO(file_content)
        reader = PdfReader(pdf_file)
        page_count = len(reader.pages)

        current_section_path = []
        current_heading = None

        for page_num, page in enumerate(reader.pages):
            text = page.extract_text()

            # Simple heading detection (lines ending with : or short lines)
            lines = text.split("\n")
            for line in lines:
                line = line.strip()
                if not line:
                    continue

                # Detect headings (short lines with specific patterns)
                if len(line) < 100 and (
                    line.endswith(":") or
                    line.isupper() or
                    (line[0].isupper() and len(line) < 50 and not line.endswith("."))
                ):
                    current_heading = line
                    current_section_path = [line]
                    continue

                # Add as paragraph
                sections.append(ParsedSection(
                    section_index=section_index,
                    section_type="paragraph",
                    title=current_heading,
                    content=line,
                    page_start=page_num + 1,
                    page_end=page_num + 1,
                    section_path=current_section_path.copy(),
                    extra_metadata={}
                ))
                section_index += 1

            # Add page marker
            sections.append(ParsedSection(
                section_index=section_index,
                section_type="page",
                title=f"Page {page_num + 1}",
                content=f"[Page {page_num + 1}]",
                page_start=page_num + 1,
                page_end=page_num + 1,
                section_path=current_section_path.copy(),
                extra_metadata={"page_number": page_num + 1}
            ))
            section_index += 1

        return ParseResult(
            revision_id=revision_id,
            page_count=page_count,
            sections=sections,
            parser_version=self.parser_version
        )

    async def _parse_docx(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse DOCX document"""
        sections = []
        section_index = 0
        page_count = 1  # DOCX doesn't have explicit pages

        doc_file = io.BytesIO(file_content)
        doc = DocxDocument(doc_file)

        current_section_path = []
        current_heading = None

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            # Detect heading from style
            if para.style.name.startswith("Heading"):
                level = para.style.name.replace("Heading ", "")
                current_heading = text
                current_section_path = [text]
                sections.append(ParsedSection(
                    section_index=section_index,
                    section_type="heading",
                    title=text,
                    content=text,
                    page_start=1,
                    page_end=1,
                    section_path=current_section_path.copy(),
                    extra_metadata={"heading_level": int(level) if level.isdigit() else 1}
                ))
            else:
                sections.append(ParsedSection(
                    section_index=section_index,
                    section_type="paragraph",
                    title=current_heading,
                    content=text,
                    page_start=1,
                    page_end=1,
                    section_path=current_section_path.copy(),
                    extra_metadata={}
                ))
            section_index += 1

        # Process tables
        for table in doc.tables:
            table_text = ""
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells)
                table_text += row_text + "\n"

            sections.append(ParsedSection(
                section_index=section_index,
                section_type="table",
                title=current_heading,
                content=table_text,
                page_start=1,
                page_end=1,
                section_path=current_section_path.copy(),
                extra_metadata={"table_rows": len(table.rows)}
            ))
            section_index += 1

        return ParseResult(
            revision_id=revision_id,
            page_count=page_count,
            sections=sections,
            parser_version=self.parser_version
        )

    async def _parse_pptx(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse PPTX document"""
        sections = []
        section_index = 0

        ppt_file = io.BytesIO(file_content)
        prs = Presentation(ppt_file)
        page_count = len(prs.slides)

        for slide_num, slide in enumerate(prs.slides):
            slide_text = ""
            for shape in slide.shapes:
                if hasattr(shape, "text"):
                    slide_text += shape.text + "\n"

            sections.append(ParsedSection(
                section_index=section_index,
                section_type="page",
                title=f"Slide {slide_num + 1}",
                content=slide_text,
                page_start=slide_num + 1,
                page_end=slide_num + 1,
                section_path=[f"Slide {slide_num + 1}"],
                extra_metadata={"slide_number": slide_num + 1}
            ))
            section_index += 1

        return ParseResult(
            revision_id=revision_id,
            page_count=page_count,
            sections=sections,
            parser_version=self.parser_version
        )

    async def _parse_markdown(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse Markdown document"""
        sections = []
        section_index = 0
        page_count = 1

        content = file_content.decode("utf-8")
        lines = content.split("\n")

        current_section_path = []
        current_heading = None

        for line in lines:
            line = line.rstrip()
            if not line:
                continue

            # Heading detection
            if line.startswith("#"):
                level = len(line) - len(line.lstrip("#"))
                text = line.lstrip("# ").strip()
                current_heading = text
                current_section_path = current_section_path[:level-1] + [text]

                sections.append(ParsedSection(
                    section_index=section_index,
                    section_type="heading",
                    title=text,
                    content=text,
                    page_start=1,
                    page_end=1,
                    section_path=current_section_path.copy(),
                    extra_metadata={"heading_level": level}
                ))
            # Code block
            elif line.startswith("```"):
                sections.append(ParsedSection(
                    section_index=section_index,
                    section_type="code",
                    title=current_heading,
                    content=line,
                    page_start=1,
                    page_end=1,
                    section_path=current_section_path.copy(),
                    extra_metadata={}
                ))
            # Regular paragraph
            else:
                sections.append(ParsedSection(
                    section_index=section_index,
                    section_type="paragraph",
                    title=current_heading,
                    content=line,
                    page_start=1,
                    page_end=1,
                    section_path=current_section_path.copy(),
                    extra_metadata={}
                ))
            section_index += 1

        return ParseResult(
            revision_id=revision_id,
            page_count=page_count,
            sections=sections,
            parser_version=self.parser_version
        )

    async def _parse_text(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse plain text document"""
        sections = []
        section_index = 0
        page_count = 1

        content = file_content.decode("utf-8")
        lines = content.split("\n")

        for line in lines:
            line = line.strip()
            if not line:
                continue

            sections.append(ParsedSection(
                section_index=section_index,
                section_type="paragraph",
                title=None,
                content=line,
                page_start=1,
                page_end=1,
                section_path=[],
                extra_metadata={}
            ))
            section_index += 1

        return ParseResult(
            revision_id=revision_id,
            page_count=page_count,
            sections=sections,
            parser_version=self.parser_version
        )

    async def _parse_html(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse HTML document"""
        # Simplified HTML parsing - remove scripts and styles
        content = file_content.decode("utf-8")

        # Basic text extraction (in production, use BeautifulSoup)
        import re
        # Remove script and style tags
        content = re.sub(r'<script[^>]*>.*?</script>', '', content, flags=re.DOTALL | re.IGNORECASE)
        content = re.sub(r'<style[^>]*>.*?</style>', '', content, flags=re.DOTALL | re.IGNORECASE)
        # Remove HTML tags
        content = re.sub(r'<[^>]+>', ' ', content)
        # Normalize whitespace
        content = re.sub(r'\s+', ' ', content)

        return await self._parse_text(content.encode("utf-8"), revision_id)

    async def _parse_csv(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse CSV document"""
        import csv
        sections = []
        section_index = 0
        page_count = 1

        content = file_content.decode("utf-8")
        lines = content.split("\n")

        reader = csv.reader(lines)
        for row in reader:
            row_text = " | ".join(cell.strip() for cell in row if cell.strip())
            if row_text:
                sections.append(ParsedSection(
                    section_index=section_index,
                    section_type="table",
                    title=None,
                    content=row_text,
                    page_start=1,
                    page_end=1,
                    section_path=[],
                    extra_metadata={"csv_row": True}
                ))
                section_index += 1

        return ParseResult(
            revision_id=revision_id,
            page_count=page_count,
            sections=sections,
            parser_version=self.parser_version
        )

    async def _parse_excel(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse Excel document"""
        # Simplified - treat as CSV-like
        return await self._parse_csv(file_content, revision_id)

    async def _parse_json(
        self, file_content: bytes, revision_id: str
    ) -> ParseResult:
        """Parse JSON document"""
        import json
        sections = []
        section_index = 0
        page_count = 1

        data = json.loads(file_content.decode("utf-8"))

        def flatten(obj, prefix=""):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    new_prefix = f"{prefix}.{key}" if prefix else key
                    yield from flatten(value, new_prefix)
            elif isinstance(obj, list):
                for i, item in enumerate(obj):
                    yield from flatten(item, f"{prefix}[{i}]")
            else:
                yield (prefix, str(obj))

        for key, value in flatten(data):
            sections.append(ParsedSection(
                section_index=section_index,
                section_type="paragraph",
                title=key,
                content=value,
                page_start=1,
                page_end=1,
                section_path=[],
                extra_metadata={"json_key": key}
            ))
            section_index += 1

        return ParseResult(
            revision_id=revision_id,
            page_count=page_count,
            sections=sections,
            parser_version=self.parser_version
        )


# Singleton instance
document_parser = DocumentParser()