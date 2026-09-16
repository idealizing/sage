from unittest.mock import AsyncMock, patch

import pytest

from sage.modules.knowledge.services.knowledge_service import ResourceNotFound, knowledge_service
from sage.modules.knowledge.services.principal import Principal


class _Result:
    async def fetchone(self):
        return None


class _Connection:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    async def execute(self, query, params):
        self.calls.append((query, params))
        return _Result()


class _ConnectionContext:
    def __init__(self, connection: _Connection) -> None:
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, *_args):
        return None


@pytest.mark.asyncio
async def test_document_lookup_is_user_bounded():
    connection = _Connection()
    fake_pool = type("Pool", (), {"connection": lambda _self: _ConnectionContext(connection)})()
    with patch("sage.modules.knowledge.services.knowledge_service.pool", fake_pool):
        with pytest.raises(ResourceNotFound):
            await knowledge_service.get_document(
                "00000000-0000-0000-0000-000000000099",
                principal=Principal.user("00000000-0000-0000-0000-000000000001"),
            )
    query, params = connection.calls[0]
    assert "d.user_id = %s" in query
    assert params[1] == "00000000-0000-0000-0000-000000000001"


@pytest.mark.asyncio
async def test_agent_principal_search_uses_owner_identity():
    principal = Principal.agent(
        agent_id="00000000-0000-0000-0000-000000000010",
        user_id="00000000-0000-0000-0000-000000000001",
    )
    retrieval = AsyncMock()
    retrieval.search.return_value = type(
        "Result",
        (),
        {
            "chunks": [],
            "total": 0,
            "query_time_ms": 1,
            "vector_results": 0,
            "text_results": 0,
        },
    )()
    connection = _Connection()
    fake_pool = type("Pool", (), {"connection": lambda _self: _ConnectionContext(connection)})()
    with (
        patch("sage.modules.knowledge.services.knowledge_service.hybrid_retrieval", retrieval),
        patch("sage.modules.knowledge.services.knowledge_service.pool", fake_pool),
        patch(
            "sage.modules.knowledge.services.knowledge_service.audit_log_service.log_event",
            new=AsyncMock(),
        ),
    ):
        await knowledge_service.search("owner document", principal=principal)
    assert retrieval.search.await_args.kwargs["user_id"] == principal.user_id
