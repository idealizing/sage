"""
文本分块器 - 多种分块策略
"""
import re
from typing import List, Dict, Any, Optional
from rag.config import rag_config


class TextSplitter:
    """文本分块器 - 支持多种策略"""

    STRATEGIES = {
        "fixed": "FixedSizeSplitter",
        "recursive": "RecursiveSplitter",
        "markdown": "MarkdownSplitter",
    }

    def __init__(
        self,
        chunk_size: int = None,
        chunk_overlap: int = None,
        strategy: str = "recursive"
    ):
        self.chunk_size = chunk_size or rag_config.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or rag_config.CHUNK_OVERLAP
        self.strategy = strategy

    def split_text(self, text: str) -> List[Dict[str, Any]]:
        """根据策略分块"""
        if strategy := self.STRATEGIES.get(self.strategy):
            splitter = eval(f"{strategy}(self.chunk_size, self.chunk_overlap)")
            return splitter.split(text)
        return self._recursive_split(text)

    def _recursive_split(self, text: str) -> List[Dict[str, Any]]:
        """递归分块（默认）"""
        if not text or not text.strip():
            return []

        # 预处理：统一换行符
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        # 尝试按段落分割
        paragraphs = self._split_by_paragraphs(text)
        if not paragraphs:
            paragraphs = [text]

        chunks = []
        current_chunk = ""
        current_size = 0

        for para in paragraphs:
            para_size = len(para)

            # 超长段落单独处理
            if para_size > self.chunk_size:
                if current_chunk:
                    chunks.append({"content": current_chunk.strip(), "index": len(chunks)})
                    current_chunk = ""
                    current_size = 0

                sub_chunks = self._split_long_text(para)
                chunks.extend(sub_chunks)
                continue

            # 检查是否需要新 chunk
            if current_size + para_size > self.chunk_size and current_chunk:
                chunks.append({"content": current_chunk.strip(), "index": len(chunks)})
                # 保留 overlap
                overlap = self._get_overlap(current_chunk)
                current_chunk = overlap + para + "\n\n"
                current_size = len(current_chunk)
            else:
                current_chunk += para + "\n\n"
                current_size += para_size + 2

        # 保存最后一个 chunk
        if current_chunk.strip():
            chunks.append({"content": current_chunk.strip(), "index": len(chunks)})

        # 重新编号
        for i, chunk in enumerate(chunks):
            chunk["index"] = i

        return chunks

    def _split_by_paragraphs(self, text: str) -> List[str]:
        """按段落分割"""
        paragraphs = text.split("\n\n")
        return [p.strip() for p in paragraphs if p.strip()]

    def _split_long_text(self, text: str) -> List[Dict[str, Any]]:
        """分割超长文本"""
        chunks = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = min(start + self.chunk_size, text_len)
            chunk_text = text[start:end]

            # 尝试在句子边界断开
            if end < text_len:
                last_punct = max(
                    chunk_text.rfind("。"),
                    chunk_text.rfind("！"),
                    chunk_text.rfind("？"),
                    chunk_text.rfind("."),
                    chunk_text.rfind("!"),
                    chunk_text.rfind("?"),
                    chunk_text.rfind("\n")
                )
                if last_punct > self.chunk_size // 2:
                    end = start + last_punct + 1
                    chunk_text = text[start:end]

            chunks.append({"content": chunk_text.strip(), "index": len(chunks)})
            start = end - self.chunk_overlap
            if start < 0:
                start = 0

        return chunks

    def _get_overlap(self, text: str) -> str:
        """获取 overlap 部分"""
        if not text:
            return ""
        overlap_size = min(self.chunk_overlap, len(text))
        return text[-overlap_size:]


class FixedSizeSplitter:
    """固定大小分块"""

    def __init__(self, chunk_size: int, chunk_overlap: int):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split(self, text: str) -> List[Dict[str, Any]]:
        if not text:
            return []

        chunks = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = start + self.chunk_size
            chunk_text = text[start:end].strip()

            if chunk_text:
                chunks.append({"content": chunk_text, "index": len(chunks)})

            start = end - self.chunk_overlap
            if start < 0 or start >= text_len:
                break

        # 重新编号
        for i, chunk in enumerate(chunks):
            chunk["index"] = i

        return chunks


class RecursiveSplitter:
    """递归分块 - 按层级分割"""

    def __init__(self, chunk_size: int, chunk_overlap: int):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        # 按层级分割：双换行 → 单换行 → 句子 → 字符
        self.separators = ["\n\n", "\n", "。", "！", "？", ".", "!", "?", ","]

    def split(self, text: str) -> List[Dict[str, Any]]:
        if not text:
            return []

        # 递归分割
        chunks = self._split_recursive(text, self.separators)

        # 重新编号
        for i, chunk in enumerate(chunks):
            chunk["index"] = i

        return chunks

    def _split_recursive(self, text: str, separators: List[str]) -> List[Dict[str, Any]]:
        """递归分割"""
        if not text or not separators:
            return [{"content": text, "index": 0}] if text else []

        # 尝试用第一个分隔符分割
        separator = separators[0]
        parts = text.split(separator)

        if len(parts) == 1:
            # 无法分割，尝试下一个分隔符
            return self._split_recursive(text, separators[1:])

        chunks = []
        current = ""

        for part in parts:
            test = current + part if current else part

            if len(test) > self.chunk_size:
                # 当前内容已满，保存并处理剩余
                if current:
                    chunks.append({"content": current.strip(), "index": len(chunks)})
                # 递归处理当前部分
                sub_chunks = self._split_recursive(part, separators[1:])
                chunks.extend(sub_chunks[:-1] if len(sub_chunks) > 1 else [])
                current = sub_chunks[-1]["content"] if sub_chunks else ""
            else:
                current = test + separator

        # 保存最后一个
        if current.strip():
            chunks.append({"content": current.strip(), "index": len(chunks)})

        return chunks


class MarkdownSplitter:
    """Markdown 专用分块 - 按标题/代码块分割"""

    def __init__(self, chunk_size: int, chunk_overlap: int):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split(self, text: str) -> List[Dict[str, Any]]:
        if not text:
            return []

        chunks = []
        lines = text.split("\n")
        current_chunk = []
        current_size = 0

        for line in lines:
            # 检测 Markdown 标题
            is_heading = line.strip().startswith("#")
            line_size = len(line) + 1

            # 如果是新章节标题且当前 chunk 不为空，保存
            if is_heading and current_chunk and current_size > self.chunk_size // 2:
                chunks.append({"content": "\n".join(current_chunk).strip(), "index": len(chunks)})

                # 保留 overlap
                overlap_lines = current_chunk[-2:] if len(current_chunk) > 2 else current_chunk
                current_chunk = overlap_lines.copy()
                current_size = sum(len(l) + 1 for l in current_chunk)

            current_chunk.append(line)
            current_size += line_size

            # 检查是否需要分块
            if current_size >= self.chunk_size and current_chunk:
                chunks.append({"content": "\n".join(current_chunk).strip(), "index": len(chunks)})
                # 保留 overlap
                overlap_lines = current_chunk[-3:] if len(current_chunk) > 3 else current_chunk
                current_chunk = overlap_lines.copy()
                current_size = sum(len(l) + 1 for l in current_chunk)

        # 保存最后一个
        if current_chunk:
            chunks.append({"content": "\n".join(current_chunk).strip(), "index": len(chunks)})

        # 重新编号
        for i, chunk in enumerate(chunks):
            chunk["index"] = i

        return chunks


# 全局默认分块器
text_splitter = TextSplitter()


def get_splitter(strategy: str = "recursive", chunk_size: int = None, chunk_overlap: int = None) -> TextSplitter:
    """���取分块器实例"""
    return TextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        strategy=strategy
    )