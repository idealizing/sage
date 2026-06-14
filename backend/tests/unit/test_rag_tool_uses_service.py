"""Refactor check: rag_tool now calls KnowledgeService.search."""
import importlib
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from sage.modules.knowledge.services.principal import Principal

# Load rag_tool module via importlib to avoid the singleton-name collision
# in sage.modules.conversations (where the package re-exports many names).
rag_tool_mod = importlib.import_module("sage.modules.conversations.rag_tool")


class TestCreateRagTool:
    @pytest.mark.asyncio
    async def test_search_delegates_to_knowledge_service(self):
        principal = Principal.user("u-1", source="chat")
        collector = rag_tool_mod.CitationCollector()
        with patch.object(
            rag_tool_mod.knowledge_service, "search",
            new=AsyncMock(return_value=MagicMock(
                chunks=[
                    MagicMock(
                        chunk_id="c-1", document_id="d-1", knowledge_base_id="kb-1",
                        content="hello world", page_start=1, page_end=1, score=0.9,
                    ),
                ],
                total=1, query_time_ms=10, search_types=["hybrid"],
            )),
        ) as search, \
             patch("sage.modules.conversations.rag_tool._bulk_filenames",
                   new=AsyncMock(return_value={"d-1": "doc.pdf"})):
            tool = rag_tool_mod.create_rag_tool(
                principal=principal,
                workspace_id="ws-1",
                allowed_kb_ids=["kb-1"],
                citation_collector=collector,
            )
            result = await tool.ainvoke({"query": "what", "top_k": 3})

        # Service was called with the right args
        search.assert_awaited_once()
        kwargs = search.await_args.kwargs
        assert kwargs["principal"] == principal
        assert kwargs["workspace_id"] == "ws-1"
        assert kwargs["knowledge_base_ids"] == ["kb-1"]
        assert kwargs["top_k"] == 3
        # Tool result is a context dict
        assert result["context"][0]["filename"] == "doc.pdf"
        assert result["total"] == 1
        # Citation collector captured the chunk
        assert len(collector.items) == 1
        assert collector.items[0]["chunk_id"] == "c-1"
        assert collector.items[0]["source"] == "doc.pdf"

    @pytest.mark.asyncio
    async def test_no_accessible_kb_returns_no_kb_message(self):
        principal = Principal.user("u-1", source="chat")
        collector = rag_tool_mod.CitationCollector()
        tool = rag_tool_mod.create_rag_tool(
            principal=principal,
            workspace_id="ws-1",
            allowed_kb_ids=[],
            citation_collector=collector,
        )
        result = await tool.ainvoke({"query": "x", "top_k": 5})
        assert result["context"] == []
        assert result["total"] == 0
        assert "no accessible KB" in result["reason"]

    @pytest.mark.asyncio
    async def test_search_failure_soft_returns_error(self):
        principal = Principal.user("u-1", source="chat")
        collector = rag_tool_mod.CitationCollector()
        with patch.object(
            rag_tool_mod.knowledge_service, "search",
            new=AsyncMock(side_effect=RuntimeError("db down")),
        ):
            tool = rag_tool_mod.create_rag_tool(
                principal=principal,
                workspace_id="ws-1",
                allowed_kb_ids=["kb-1"],
                citation_collector=collector,
            )
            result = await tool.ainvoke({"query": "x", "top_k": 3})
        assert result["context"] == []
        assert result["total"] == 0
        assert "db down" in result["error"]

    @pytest.mark.asyncio
    async def test_top_k_capped_at_5(self):
        principal = Principal.user("u-1", source="chat")
        collector = rag_tool_mod.CitationCollector()
        with patch.object(
            rag_tool_mod.knowledge_service, "search",
            new=AsyncMock(return_value=MagicMock(chunks=[], total=0, query_time_ms=1, search_types=[])),
        ) as search:
            tool = rag_tool_mod.create_rag_tool(
                principal=principal,
                workspace_id="ws-1",
                allowed_kb_ids=["kb-1"],
                citation_collector=collector,
            )
            await tool.ainvoke({"query": "x", "top_k": 7})
        # top_k is capped to 5 before being passed to the service
        assert search.await_args.kwargs["top_k"] == 5

    @pytest.mark.asyncio
    async def test_tool_schema_excludes_kb_ids(self):
        """The public tool schema must NOT include knowledge_base_ids."""
        from langchain_core.utils.function_calling import convert_to_openai_function
        tool = rag_tool_mod.create_rag_tool(
            principal=Principal.user("u-1"),
            workspace_id="ws-1",
            allowed_kb_ids=["kb-1"],
            citation_collector=rag_tool_mod.CitationCollector(),
        )
        schema = convert_to_openai_function(tool)
        params = schema.get("parameters", {}).get("properties", {})
        assert "knowledge_base_ids" not in params
        assert "kb_ids" not in params
        assert "query" in params
        assert "top_k" in params

    def test_citation_collector_dedupes(self):
        c = rag_tool_mod.CitationCollector()
        c.add(chunk_id="x", document_id="d", knowledge_base_id="kb",
              filename="a.pdf", content="x", page_start=1, page_end=1, score=0.5)
        c.add(chunk_id="x", document_id="d", knowledge_base_id="kb",
              filename="a.pdf", content="x", page_start=1, page_end=1, score=0.5)
        c.add(chunk_id="y", document_id="d", knowledge_base_id="kb",
              filename="a.pdf", content="y", page_start=1, page_end=1, score=0.5)
        assert len(c.items) == 2
        assert {it["chunk_id"] for it in c.items} == {"x", "y"}
