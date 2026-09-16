from unittest.mock import AsyncMock, patch

import pytest

from sage.modules.conversations.rag_tool import CitationCollector, create_rag_tool
from sage.modules.knowledge.services.hybrid_retrieval import SearchChunk, SearchResult
from sage.modules.knowledge.services.principal import Principal


@pytest.mark.asyncio
async def test_personal_rag_tool_closes_search_and_citation_loop():
    collector = CitationCollector()
    tool = create_rag_tool(
        principal=Principal.user("00000000-0000-0000-0000-000000000001", source="chat"),
        citation_collector=collector,
        session_id="00000000-0000-0000-0000-000000000020",
    )
    result = SearchResult(
        chunks=[SearchChunk(
            chunk_id="00000000-0000-0000-0000-000000000030",
            document_id="00000000-0000-0000-0000-000000000040",
            content="Grounded answer",
            context_content="Parent context",
            page_start=2,
            page_end=2,
            section_path=["Guide"],
            score=0.03,
            search_type="hybrid",
        )],
        total=1,
        query_time_ms=4,
        vector_results=1,
        text_results=1,
    )
    with (
        patch(
            "sage.modules.conversations.rag_tool.knowledge_service.search",
            new=AsyncMock(return_value=result),
        ) as search,
        patch(
            "sage.modules.conversations.rag_tool._filenames",
            new=AsyncMock(return_value={result.chunks[0].document_id: "guide.pdf"}),
        ),
    ):
        response = await tool.ainvoke({"query": "question", "top_k": 3})
    assert response["total"] == 1
    assert collector.items[0]["source"] == "guide.pdf"
    assert search.await_args.kwargs["principal"].user_id.endswith("0001")
    assert set(tool.args_schema.model_fields) == {"query", "top_k"}
