"""Validated batched embedding client."""

from __future__ import annotations

import logging

import httpx

from sage.core.settings import settings

logger = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self) -> None:
        self.api_key = settings.embedding_api_key
        self.base_url = settings.embedding_base_url.rstrip("/")
        self.model_id = settings.embedding_model_id
        self.dimensions = settings.embedding_dims
        self.batch_size = settings.rag_batch_size

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        embeddings: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            embeddings.extend(await self._embed_batch(texts[start:start + self.batch_size]))
        if len(embeddings) != len(texts):
            raise RuntimeError("embedding response count did not match the request")
        return embeddings

    async def embed_query(self, query: str) -> list[float]:
        result = await self._embed_batch([query])
        if len(result) != 1:
            raise RuntimeError("embedding service returned no query vector")
        return result[0]

    async def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.base_url}/embeddings",
                    headers=headers,
                    json={
                        "model": self.model_id,
                        "input": texts,
                        "dimensions": self.dimensions,
                    },
                )
                response.raise_for_status()
            payload = response.json()
            raw_items = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(raw_items, list) or len(raw_items) != len(texts):
                raise RuntimeError("embedding response has an invalid data array")
            indexed: list[tuple[int, list[float]]] = []
            for fallback_index, item in enumerate(raw_items):
                if not isinstance(item, dict) or not isinstance(item.get("embedding"), list):
                    raise RuntimeError("embedding response contains an invalid vector")
                raw_vector = item["embedding"]
                if len(raw_vector) != self.dimensions:
                    raise RuntimeError(
                        f"embedding dimensions mismatch: expected {self.dimensions}, got {len(raw_vector)}"
                    )
                try:
                    vector = [float(value) for value in raw_vector]
                except (TypeError, ValueError) as exc:
                    raise RuntimeError("embedding vector contains a non-numeric value") from exc
                index = item.get("index", fallback_index)
                if not isinstance(index, int) or not 0 <= index < len(texts):
                    raise RuntimeError("embedding response contains an invalid index")
                indexed.append((index, vector))
            indexed.sort(key=lambda entry: entry[0])
            if [index for index, _ in indexed] != list(range(len(texts))):
                raise RuntimeError("embedding response indexes are incomplete")
            return [vector for _, vector in indexed]
        except (httpx.HTTPError, ValueError, RuntimeError):
            logger.exception("Embedding request failed", extra={"batch_size": len(texts)})
            raise

    @staticmethod
    def vector_to_db_format(vector: list[float]) -> str:
        return "[" + ",".join(f"{value:.7f}" for value in vector) + "]"


embedding_service = EmbeddingService()
