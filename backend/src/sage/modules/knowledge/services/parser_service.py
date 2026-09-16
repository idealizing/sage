"""Structure-preserving parsers for the supported personal-knowledge formats."""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any

from PyPDF2 import PdfReader
from docx import Document as DocxDocument
from pptx import Presentation


@dataclass(slots=True)
class ParsedSection:
    section_index: int
    section_type: str
    title: str | None
    content: str
    page_start: int
    page_end: int
    section_path: list[str]
    extra_metadata: dict[str, Any]


@dataclass(slots=True)
class ParseResult:
    revision_id: str
    page_count: int
    sections: list[ParsedSection]
    parser_version: str = "2.0"


class DocumentParser:
    parser_version = "2.0"

    async def parse(self, file_content: bytes, file_type: str, revision_id: str) -> ParseResult:
        parsers = {
            "pdf": self._parse_pdf,
            "docx": self._parse_docx,
            "pptx": self._parse_pptx,
            "md": self._parse_markdown,
            "txt": self._parse_text,
        }
        parser = parsers.get(file_type.lower())
        if not parser:
            raise ValueError(f"Unsupported file type: {file_type}")
        return parser(file_content, revision_id)

    def _parse_pdf(self, content: bytes, revision_id: str) -> ParseResult:
        reader = PdfReader(io.BytesIO(content))
        sections: list[ParsedSection] = []
        current_title: str | None = None
        for page_index, page in enumerate(reader.pages, start=1):
            for line in (page.extract_text() or "").splitlines():
                text = line.strip()
                if not text:
                    continue
                if self._looks_like_heading(text):
                    current_title = text
                    section_type = "heading"
                else:
                    section_type = "paragraph"
                sections.append(self._section(
                    len(sections), section_type, text, page_index,
                    current_title, [current_title] if current_title else [],
                ))
        return self._result(revision_id, max(len(reader.pages), 1), sections)

    def _parse_docx(self, content: bytes, revision_id: str) -> ParseResult:
        document = DocxDocument(io.BytesIO(content))
        sections: list[ParsedSection] = []
        path: list[str] = []
        title: str | None = None
        for paragraph in document.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue
            is_heading = paragraph.style.name.startswith("Heading")
            if is_heading:
                title = text
                level_text = paragraph.style.name.replace("Heading", "").strip()
                level = int(level_text) if level_text.isdigit() else 1
                path = path[: max(level - 1, 0)] + [text]
            sections.append(self._section(
                len(sections), "heading" if is_heading else "paragraph",
                text, 1, title, path.copy(),
            ))
        for table in document.tables:
            rows = [" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows]
            table_text = "\n".join(row for row in rows if row.strip(" |"))
            if table_text:
                sections.append(self._section(
                    len(sections), "table", table_text, 1, title, path.copy(),
                    {"rows": len(rows)},
                ))
        return self._result(revision_id, 1, sections)

    def _parse_pptx(self, content: bytes, revision_id: str) -> ParseResult:
        presentation = Presentation(io.BytesIO(content))
        sections: list[ParsedSection] = []
        for slide_index, slide in enumerate(presentation.slides, start=1):
            texts = [shape.text.strip() for shape in slide.shapes if hasattr(shape, "text") and shape.text.strip()]
            if texts:
                sections.append(self._section(
                    len(sections), "page", "\n".join(texts), slide_index,
                    texts[0], [texts[0]], {"slide_number": slide_index},
                ))
        return self._result(revision_id, max(len(presentation.slides), 1), sections)

    def _parse_markdown(self, content: bytes, revision_id: str) -> ParseResult:
        sections: list[ParsedSection] = []
        path: list[str] = []
        title: str | None = None
        in_code = False
        code_lines: list[str] = []
        for raw_line in content.decode("utf-8-sig").splitlines():
            line = raw_line.rstrip()
            if line.startswith("```"):
                if in_code and code_lines:
                    sections.append(self._section(
                        len(sections), "code", "\n".join(code_lines), 1, title, path.copy(),
                    ))
                    code_lines = []
                in_code = not in_code
                continue
            if in_code:
                code_lines.append(line)
                continue
            text = line.strip()
            if not text:
                continue
            if text.startswith("#"):
                level = len(text) - len(text.lstrip("#"))
                title = text[level:].strip()
                path = path[: max(level - 1, 0)] + [title]
                section_type = "heading"
                text = title
            else:
                section_type = "paragraph"
            sections.append(self._section(
                len(sections), section_type, text, 1, title, path.copy(),
            ))
        if code_lines:
            sections.append(self._section(
                len(sections), "code", "\n".join(code_lines), 1, title, path.copy(),
            ))
        return self._result(revision_id, 1, sections)

    def _parse_text(self, content: bytes, revision_id: str) -> ParseResult:
        sections = [
            self._section(index, "paragraph", line.strip(), 1, None, [])
            for index, line in enumerate(
                line for line in content.decode("utf-8-sig").splitlines() if line.strip()
            )
        ]
        return self._result(revision_id, 1, sections)

    @staticmethod
    def _looks_like_heading(text: str) -> bool:
        return len(text) <= 80 and (text.endswith(":") or text.endswith("：") or text.isupper())

    @staticmethod
    def _section(
        index: int,
        section_type: str,
        content: str,
        page: int,
        title: str | None,
        path: list[str],
        metadata: dict[str, Any] | None = None,
    ) -> ParsedSection:
        return ParsedSection(
            section_index=index,
            section_type=section_type,
            title=title,
            content=content,
            page_start=page,
            page_end=page,
            section_path=path,
            extra_metadata=metadata or {},
        )

    def _result(self, revision_id: str, pages: int, sections: list[ParsedSection]) -> ParseResult:
        return ParseResult(
            revision_id=revision_id,
            page_count=pages,
            sections=sections,
            parser_version=self.parser_version,
        )


document_parser = DocumentParser()
