"""Embedding service for document vectors"""
import json
import logging
from typing import List, Dict, Any
import httpx
from sage.core.settings import settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Embedding service using external API"""

    def __init__(self):
        self.api_key = settings.embedding_api_key
        self.base_url = settings.embedding_base_url
        self.model_id = settings.embedding_model_id
        self.dimensions = settings.embedding_dims
        self.batch_size = settings.rag_batch_size

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Batch embed texts"""
        if not texts:
            return []

        all_embeddings = []

        # Process in batches
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i:i + self.batch_size]
            embeddings = await self._embed_batch(batch)
            all_embeddings.extend(embeddings)

        return all_embeddings

    async def embed_query(self, query: str) -> List[float]:
        """Embed a single query"""
        embeddings = await self._embed_batch([query])
        return embeddings[0] if embeddings else [0.0] * self.dimensions

    async def _embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Call embedding API for a batch"""
        if not texts:
            return []

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        payload = {
            "model": self.model_id,
            "input": texts
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/embeddings",
                    headers=headers,
                    json=payload
                )
                response.raise_for_status()
                data = response.json()

                # Extract embeddings from response
                embeddings = []
                for item in data.get("data", []):
                    embeddings.append(item.get("embedding", []))

                # Pad or truncate to expected dimensions
                result = []
                for emb in embeddings:
                    if len(emb) < self.dimensions:
                        emb.extend([0.0] * (self.dimensions - len(emb)))
                    elif len(emb) > self.dimensions:
                        emb = emb[:self.dimensions]
                    result.append(emb)

                return result

            except Exception as e:
                logger.error("Embedding API error: %s", e)
                # Return zero vectors on error
                return [[0.0] * self.dimensions for _ in texts]

    def vector_to_db_format(self, vector: List[float]) -> str:
        """Convert vector to halfvec literal for pgvector: '[v1,v2,...]'"""
        return "[" + ",".join(f"{v:.7f}" for v in vector) + "]"

    def vector_from_db_format(self, vector_str: str) -> List[float]:
        """Convert halfvec literal string back to List[float]"""
        if not vector_str:
            return [0.0] * self.dimensions
        try:
            inner = vector_str.strip().lstrip("[").rstrip("]")
            return [float(x) for x in inner.split(",") if x.strip()]
        except (ValueError, AttributeError):
            return [0.0] * self.dimensions


# Singleton instance
embedding_service = EmbeddingService()