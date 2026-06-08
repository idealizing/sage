"""
文本分块器 - 滚动窗口分块策略
"""
from typing import List, Dict, Any
from rag.config import rag_config


class TextSplitter:
    """文本分块器"""

    def __init__(
        self,
        chunk_size: int = None,
        chunk_overlap: int = None
    ):
        self.chunk_size = chunk_size or rag_config.CHUNK_SIZE
        self.chunk_overlap = chunk_overlap or rag_config.CHUNK_OVERLAP

    def split_text(self, text: str) -> List[Dict[str, Any]]:
        """
        将文本分块

        Returns:
            List[{"content": str, "index": int}]
        """
        if not text or not text.strip():
            return []

        # 预处理：按段落分割
        paragraphs = self._split_into_paragraphs(text)
        if not paragraphs:
            return []

        chunks = []
        current_chunk = ""
        current_size = 0

        for para in paragraphs:
            para_size = len(para)

            # 如果单个段落就超过 chunk_size，需要进一步分割
            if para_size > self.chunk_size:
                # 先保存当前累积的内容
                if current_chunk:
                    chunks.append({
                        "content": current_chunk.strip(),
                        "index": len(chunks)
                    })
                    current_chunk = ""
                    current_size = 0

                # 对超长段落进行分割
                sub_chunks = self._split_long_paragraph(para)
                chunks.extend(sub_chunks)
                continue

            # 检查添加当前段落是否会超过 chunk_size
            if current_size + para_size > self.chunk_size and current_chunk:
                # 保存当前 chunk
                chunks.append({
                    "content": current_chunk.strip(),
                    "index": len(chunks)
                })

                # 保留 overlap 部分
                overlap_text = self._get_overlap_text(current_chunk)
                current_chunk = overlap_text + para + "\n\n"
                current_size = len(current_chunk)
            else:
                # 添加到当前 chunk
                current_chunk += para + "\n\n"
                current_size += para_size + 2

        # 保存最后一个 chunk
        if current_chunk.strip():
            chunks.append({
                "content": current_chunk.strip(),
                "index": len(chunks)
            })

        # 重新编号
        for i, chunk in enumerate(chunks):
            chunk["index"] = i

        return chunks

    def _split_into_paragraphs(self, text: str) -> List[str]:
        """按段落分割文本"""
        # 统一换行符
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        # 按空行分割
        paragraphs = text.split("\n\n")

        # 过滤空段落
        result = []
        for para in paragraphs:
            para = para.strip()
            if para:
                result.append(para)

        return result

    def _split_long_paragraph(self, text: str) -> List[Dict[str, Any]]:
        """分割超长段落"""
        chunks = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = start + self.chunk_size
            chunk_text = text[start:end]

            # 尝试在句子边界断开
            if end < text_len:
                # 找到最后一个句号、逗号或换行
                last_punctuation = max(
                    chunk_text.rfind("。"),
                    chunk_text.rfind("."),
                    chunk_text.rfind(","),
                    chunk_text.rfind("，"),
                    chunk_text.rfind("\n")
                )
                if last_punctuation > self.chunk_size // 2:
                    end = start + last_punctuation + 1
                    chunk_text = text[start:end]

            chunks.append({
                "content": chunk_text.strip(),
                "index": len(chunks)
            })

            # 移动起始位置（考虑 overlap）
            start = end - self.chunk_overlap
            if start < 0:
                start = 0

        return chunks

    def _get_overlap_text(self, text: str) -> str:
        """获取 overlap 部分"""
        if not text:
            return ""

        # 获取最后 chunk_overlap 个字符
        overlap_size = min(self.chunk_overlap, len(text))
        return text[-overlap_size:]


text_splitter = TextSplitter()