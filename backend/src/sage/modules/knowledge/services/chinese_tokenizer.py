"""Chinese text tokenizer using jieba"""
import atexit
from pathlib import Path

import jieba

from sage.core.settings import settings
import jieba.analyse
from typing import List
from functools import lru_cache


class ChineseTokenizer:
    """Chinese text tokenizer with jieba"""

    def __init__(self):
        # Configure jieba
        jieba.setLogLevel(jieba.logging.INFO)

        # Load custom dictionary if exists
        custom_dict_path = settings.jieba_dict_path
        if custom_dict_path and Path(custom_dict_path).exists():
            jieba.load_userdict(custom_dict_path)

        self.enable_parallel = settings.jieba_parallel > 0
        if self.enable_parallel:
            jieba.enable_parallel(settings.jieba_parallel)
            atexit.register(jieba.disable_parallel)

    @lru_cache(maxsize=1000)
    def tokenize(self, text: str) -> List[str]:
        """Tokenize Chinese text into words"""
        if not text:
            return []

        # Cut text into words
        words = list(jieba.cut(text))

        # Filter out punctuation and whitespace
        filtered = [
            w.strip() for w in words
            if w.strip() and not self._is_punctuation(w)
        ]

        return filtered

    @lru_cache(maxsize=1000)
    def tokenize_for_search(self, text: str) -> List[str]:
        """Tokenize for search with keyword extraction"""
        if not text:
            return []

        # Use jieba's TF-IDF keyword extraction
        keywords = jieba.analyse.extract_tags(text, topK=20, withWeight=False)

        # Also get regular tokenization for fuzzy matching
        tokens = self.tokenize(text)

        # Combine and deduplicate
        combined = list(set(keywords + tokens))

        return combined

    def _is_punctuation(self, text: str) -> bool:
        """Check if text is punctuation"""
        punctuation = set('，。！？；：""''（）【】《》、|——…·～`@#$%^&*_+-=<>[]{}|/\\ \t\n\r0123456789')
        return all(c in punctuation for c in text)

    def get_ngrams(self, text: str, n: int = 2) -> List[str]:
        """Get character n-grams for fuzzy matching"""
        text = text.replace(" ", "")
        if len(text) < n:
            return [text] if text else []

        ngrams = []
        for i in range(len(text) - n + 1):
            ngrams.append(text[i:i+n])

        return ngrams

    def segment_for_indexing(self, text: str) -> str:
        """Segment text for full-text search indexing"""
        if not text:
            return ""

        tokens = self.tokenize(text)

        # Convert to search-friendly format
        # Use space to separate words for PostgreSQL tsvector
        return " ".join(tokens)

    def build_query_tokens(self, query: str) -> List[str]:
        """Build query tokens with synonyms expansion"""
        tokens = self.tokenize(query)

        # TODO: Add synonym expansion here if needed

        return tokens


# Singleton instance
chinese_tokenizer = ChineseTokenizer()