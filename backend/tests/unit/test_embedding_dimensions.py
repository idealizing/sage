import json

import httpx
import pytest

from sage.modules.knowledge.services.embedding_service import EmbeddingService


@pytest.mark.asyncio
async def test_embedding_requests_the_database_vector_dimensions(monkeypatch):
    client = httpx.AsyncClient

    def respond(request):
        payload = json.loads(request.content)
        # Emulate a provider whose default dimension differs from the schema.
        dimensions = payload.get("dimensions", 2048)
        return httpx.Response(200, json={
            "data": [{"index": 0, "embedding": [0.25] * dimensions}],
        })

    transport = httpx.MockTransport(respond)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=transport, **kwargs))
    service = EmbeddingService()
    service.dimensions = 1024
    vector = await service.embed_query("deployment verification")
    assert len(vector) == 1024


@pytest.mark.asyncio
async def test_provider_ignoring_dimensions_is_rejected(monkeypatch):
    client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={
        "data": [{"index": 0, "embedding": [0.25] * 2048}],
    }))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=transport, **kwargs))
    service = EmbeddingService()
    service.dimensions = 1024
    with pytest.raises(RuntimeError, match="expected 1024, got 2048"):
        await service.embed_query("deployment verification")
