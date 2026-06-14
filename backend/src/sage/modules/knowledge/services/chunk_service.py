"""Chunk service for text splitting with parent-child chunks"""
from typing import List, Dict, Any
from dataclasses import dataclass

from sage.modules.knowledge.services.parser_service import ParsedSection, ParseResult
from sage.modules.knowledge.services.chinese_tokenizer import chinese_tokenizer
from sage.core.settings import settings

# Chunk configuration from environment
PARENT_CHUNK_SIZE = settings.rag_parent_chunk_size
CHILD_CHUNK_SIZE = settings.rag_child_chunk_size
CHILD_CHUNK_OVERLAP = settings.rag_child_chunk_overlap


@dataclass
class Chunk:
    """Chunk data"""
    content: str
    context_content: str  # Parent chunk or extended context
    search_text: str  # Tokenized text for full-text search
    chunk_index: int
    parent_chunk_id: str = None
    page_start: int = 1
    page_end: int = 1
    section_path: List[str] = None
    extra_metadata: Dict[str, Any] = None
    token_count: int = 0


@dataclass
class ChunkResult:
    """Chunking result"""
    revision_id: str
    chunks: List[Chunk]
    chunker_version: str = "1.0"


class ChunkService:
    """Text chunking service with parent-child support"""

    def __init__(self):
        self.chunker_version = "1.0"
        self.parent_size = PARENT_CHUNK_SIZE
        self.child_size = CHILD_CHUNK_SIZE
        self.child_overlap = CHILD_CHUNK_OVERLAP

    async def chunk(
        self,
        parse_result: ParseResult,
        revision_id: str
    ) -> ChunkResult:
        """Chunk parsed sections into parent-child chunks"""
        chunks = []

        # Combine all section content for processing
        all_content = []
        for section in parse_result.sections:
            all_content.append({
                "content": section.content,
                "page_start": section.page_start,
                "page_end": section.page_end,
                "section_path": section.section_path,
                "section_type": section.section_type,
                "title": section.title,
                "extra_metadata": section.extra_metadata
            })

        if not all_content:
            return ChunkResult(revision_id=revision_id, chunks=[], chunker_version=self.chunker_version)

        # First, create parent chunks
        parent_chunks = self._create_parent_chunks(all_content)

        # Then, create child chunks from parent chunks
        parent_id = None
        for parent_idx, parent in enumerate(parent_chunks):
            # Create child chunks from parent
            child_chunks = self._create_child_chunks(
                parent["content"],
                parent_idx,
                parent["page_start"],
                parent["page_end"],
                parent["section_path"]
            )

            for child in child_chunks:
                chunks.append(Chunk(
                    content=child["content"],
                    context_content=parent["content"],  # Parent context (virtual, not stored as row)
                    search_text=chinese_tokenizer.segment_for_indexing(child["content"]),
                    chunk_index=child["chunk_index"],
                    parent_chunk_id=None,  # parents are virtual — only context_content carries the linkage
                    page_start=child["page_start"],
                    page_end=child["page_end"],
                    section_path=child["section_path"],
                    extra_metadata=child.get("extra_metadata", {}),
                    token_count=self._estimate_tokens(child["content"])
                ))

        return ChunkResult(
            revision_id=revision_id,
            chunks=chunks,
            chunker_version=self.chunker_version
        )

    def _create_parent_chunks(self, content_items: List[Dict]) -> List[Dict]:
        """Create parent chunks from content items"""
        parent_chunks = []
        current_chunk = ""
        current_pages = []
        current_path = []
        chunk_index = 0
        parent_id = None

        for item in content_items:
            text = item.get("content", "")
            if not text:
                continue

            # If adding this item would exceed the size, start a new chunk
            if len(current_chunk) + len(text) > self.parent_size and current_chunk:
                parent_id = f"parent_{chunk_index}"
                parent_chunks.append({
                    "id": parent_id,
                    "content": current_chunk.strip(),
                    "page_start": min(current_pages) if current_pages else 1,
                    "page_end": max(current_pages) if current_pages else 1,
                    "section_path": current_path.copy() if current_path else [],
                    "chunk_index": chunk_index
                })
                chunk_index += 1
                current_chunk = ""
                current_pages = []
                current_path = item.get("section_path", []).copy()

            current_chunk += text + "\n"
            if item.get("page_start"):
                current_pages.append(item["page_start"])
            if item.get("section_path") and not current_path:
                current_path = item.get("section_path", []).copy()

        # Add the last chunk
        if current_chunk:
            parent_id = f"parent_{chunk_index}"
            parent_chunks.append({
                "id": parent_id,
                "content": current_chunk.strip(),
                "page_start": min(current_pages) if current_pages else 1,
                "page_end": max(current_pages) if current_pages else 1,
                "section_path": current_path.copy() if current_path else [],
                "chunk_index": chunk_index
            })

        return parent_chunks

    def _create_child_chunks(
        self,
        parent_content: str,
        parent_index: int,
        page_start: int,
        page_end: int,
        section_path: List[str]
    ) -> List[Dict]:
        """Create child chunks from parent content"""
        child_chunks = []

        # Split by paragraphs or sentences
        paragraphs = parent_content.split("\n\n")
        current_child = ""
        child_index = 0
        start_idx = 0

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            # If adding this paragraph would exceed the size, start a new child chunk
            if len(current_child) + len(para) > self.child_size and current_child:
                child_chunks.append({
                    "content": current_child.strip(),
                    "chunk_index": parent_index * 100 + child_index,
                    "page_start": page_start,
                    "page_end": page_end,
                    "section_path": section_path.copy(),
                    "extra_metadata": {
                        "parent_index": parent_index,
                        "child_index": child_index,
                        "overlap": self.child_overlap
                    }
                })
                child_index += 1

                # Keep overlap from previous chunk
                if self.child_overlap > 0 and len(current_child) > self.child_overlap:
                    current_child = current_child[-self.child_overlap:]
                else:
                    current_child = ""

            current_child += para + "\n"

        # Add last child chunk
        if current_child:
            child_chunks.append({
                "content": current_child.strip(),
                "chunk_index": parent_index * 100 + child_index,
                "page_start": page_start,
                "page_end": page_end,
                "section_path": section_path.copy(),
                "extra_metadata": {
                    "parent_index": parent_index,
                    "child_index": child_index,
                    "overlap": self.child_overlap
                }
            })

        # If no child chunks were created (very short content), create one from all
        if not child_chunks:
            child_chunks.append({
                "content": parent_content.strip()[:self.child_size],
                "chunk_index": parent_index * 100,
                "page_start": page_start,
                "page_end": page_end,
                "section_path": section_path.copy(),
                "extra_metadata": {"parent_index": parent_index, "child_index": 0}
            })

        return child_chunks

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count (rough approximation: 1 token ≈ 4 chars)"""
        return len(text) // 4


# Singleton instance
chunk_service = ChunkService()