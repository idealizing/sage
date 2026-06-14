"""Unit tests for KnowledgeService.

Focus on:
  - Principal dispatch (user / agent)
  - Audit log writing carries agent_id / source / principal_type
  - rag_search_logs gets the same provenance columns
  - PermissionDenied / ResourceNotFound raised correctly
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from sage.modules.knowledge.services.hybrid_retrieval import SearchChunk, SearchResult
from sage.modules.knowledge.services import permission_service as perm_mod
from sage.modules.knowledge.services.principal import Principal


def _wire_pool(mock_pool):
    mock_conn = AsyncMock()
    mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_pool.connection.return_value.__aexit__ = AsyncMock(return_value=None)
    return mock_conn


def _fetchone_result(row):
    cursor = MagicMock()
    cursor.fetchone = AsyncMock(return_value=row)
    return cursor


def _fetchall_result(rows):
    cursor = MagicMock()
    cursor.fetchall = AsyncMock(return_value=rows)
    return cursor


# =============================================================================
# search()
# =============================================================================

class TestSearchUser:
    @pytest.mark.asyncio
    async def test_user_search_passes_effective_kbs_to_retrieval(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "resolve_kb_scope",
                          new=AsyncMock(return_value=["kb-1", "kb-2"])) as resolve, \
             patch.object(mod.hybrid_retrieval, "search",
                          new=AsyncMock(return_value=SearchResult(
                              chunks=[], total=0, query_time_ms=10,
                              search_types=["vector", "fulltext"]))) as ret_search, \
             patch.object(mod.knowledge_service, "_log_search", new=AsyncMock()) as log_search, \
             patch.object(mod.knowledge_service._audit, "log_event", new=AsyncMock()) as audit:
            result = await mod.knowledge_service.search(
                "hello", principal=Principal.user("u-1"),
                workspace_id="ws-1", knowledge_base_ids=["kb-1", "kb-2"], top_k=3,
            )
            assert result.total == 0
            resolve.assert_awaited_once()
            args, _ = resolve.call_args
            assert args[0] == Principal.user("u-1")
            assert args[1] == "ws-1"
            assert args[2] == ["kb-1", "kb-2"]
            ret_search.assert_awaited_once_with(
                query="hello", knowledge_base_ids=["kb-1", "kb-2"],
                top_k=3, search_types=None,
            )
            log_search.assert_awaited_once()
            audit.assert_awaited_once()
            audit_kwargs = audit.call_args.kwargs
            assert audit_kwargs["user_id"] == "u-1"
            assert audit_kwargs["agent_id"] is None
            assert audit_kwargs["principal_type"] == "user"
            assert audit_kwargs["source"] == "web"

    @pytest.mark.asyncio
    async def test_user_search_with_no_kbs_returns_empty(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "resolve_kb_scope",
                          new=AsyncMock(return_value=[])), \
             patch.object(mod.hybrid_retrieval, "search",
                          new=AsyncMock(return_value=SearchResult(
                              chunks=[], total=0, query_time_ms=1,
                              search_types=[]))), \
             patch.object(mod.knowledge_service, "_log_search", new=AsyncMock()), \
             patch.object(mod.knowledge_service._audit, "log_event", new=AsyncMock()):
            result = await mod.knowledge_service.search(
                "x", principal=Principal.user("u-1"), workspace_id="ws-1",
            )
            assert result.total == 0

    @pytest.mark.asyncio
    async def test_user_search_empty_query_raises(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with pytest.raises(ValueError, match="non-empty"):
            await mod.knowledge_service.search(
                "", principal=Principal.user("u-1"), workspace_id="ws-1"
            )


class TestSearchAgent:
    @pytest.mark.asyncio
    async def test_agent_search_audit_carries_mcp_source(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "resolve_kb_scope",
                          new=AsyncMock(return_value=["kb-1"])), \
             patch.object(mod.hybrid_retrieval, "search",
                          new=AsyncMock(return_value=SearchResult(
                              chunks=[SearchChunk(
                                  chunk_id="c-1", document_id="d-1", knowledge_base_id="kb-1",
                                  content="x", context_content="", page_start=1, page_end=1,
                                  section_path=[], score=0.5, search_type="hybrid",
                              )],
                              total=1, query_time_ms=5, search_types=["vector"]))), \
             patch.object(mod.knowledge_service, "_log_search", new=AsyncMock()) as log_search, \
             patch.object(mod.knowledge_service._audit, "log_event", new=AsyncMock()) as audit:
            principal = Principal.agent("a-1", "u-1")
            result = await mod.knowledge_service.search(
                "q", principal=principal, workspace_id="ws-1", top_k=5,
            )
            assert result.total == 1
            audit_kwargs = audit.call_args.kwargs
            assert audit_kwargs["agent_id"] == "a-1"
            assert audit_kwargs["user_id"] == "u-1"  # bound user
            assert audit_kwargs["principal_type"] == "agent"
            assert audit_kwargs["source"] == "mcp"
            log_kwargs = log_search.call_args.kwargs
            assert log_kwargs["principal"].agent_id == "a-1"
            assert log_kwargs["principal"].source == "mcp"


class TestLogSearch:
    @pytest.mark.asyncio
    async def test_log_search_inserts_into_rag_search_logs(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch("sage.modules.knowledge.services.knowledge_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=MagicMock())
            result = SearchResult(
                chunks=[], total=2, query_time_ms=15, search_types=["vector", "fulltext"]
            )
            await mod.knowledge_service._log_search(
                principal=Principal.agent("a-1", "u-1"),
                workspace_id="ws-1",
                kb_ids=["kb-1"],
                query="what is x",
                result=result,
                elapsed_ms=15,
            )
            assert mock_conn.execute.await_count == 1
            args = mock_conn.execute.await_args[0]
            sql = args[0]
            params = args[1]
            assert "INSERT INTO rag_search_logs" in sql
            assert "agent_id" in sql and "source" in sql
            # params: id, user_id, workspace_id, query, kb_ids, final_results, elapsed_ms, is_agent, agent_id, source
            assert params[1] == "u-1"          # user_id (bound)
            assert params[2] == "ws-1"
            assert params[3] == "what is x"
            assert params[4] == ["kb-1"]
            assert params[5] == 2              # final_results
            assert params[6] == 15
            assert params[7] is True           # is_agent_triggered
            assert params[8] == "a-1"
            assert params[9] == "mcp"


# =============================================================================
# get_document()
# =============================================================================

class TestGetDocument:
    @pytest.mark.asyncio
    async def test_not_found_raises(self):
        from sage.modules.knowledge.services import knowledge_service as mod
        from sage.modules.knowledge.services.knowledge_service import ResourceNotFound

        with patch("sage.modules.knowledge.services.knowledge_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(None))
            with pytest.raises(ResourceNotFound):
                await mod.knowledge_service.get_document("doc-1", principal=Principal.user("u-1"))

    @pytest.mark.asyncio
    async def test_permission_denied_raises(self):
        from sage.modules.knowledge.services import knowledge_service as mod
        from sage.modules.knowledge.services.knowledge_service import DocumentInfo, PermissionDenied

        with patch.object(perm_mod.PermissionService, "can_read_document",
                          new=AsyncMock(return_value=False)), \
             patch.object(mod.knowledge_service, "_fetch_document",
                          new=AsyncMock(return_value=DocumentInfo(
                              id="doc-1", knowledge_base_id="kb-1", filename="a.pdf",
                              file_type="pdf", status="ready", current_revision_id=None,
                              created_at=None))):
            with pytest.raises(PermissionDenied):
                await mod.knowledge_service.get_document("doc-1", principal=Principal.user("u-1"))

    @pytest.mark.asyncio
    async def test_happy_path_audit_includes_source(self):
        from sage.modules.knowledge.services import knowledge_service as mod
        from sage.modules.knowledge.services.knowledge_service import DocumentInfo

        with patch.object(perm_mod.PermissionService, "can_read_document",
                          new=AsyncMock(return_value=True)), \
             patch.object(mod.knowledge_service, "_fetch_document",
                          new=AsyncMock(return_value=DocumentInfo(
                              id="doc-1", knowledge_base_id="kb-1", filename="a.pdf",
                              file_type="pdf", status="ready", current_revision_id=None,
                              created_at=None))) as fetch, \
             patch.object(mod.knowledge_service._audit, "log_event", new=AsyncMock()) as audit:
            doc = await mod.knowledge_service.get_document(
                "doc-1", principal=Principal.agent("a-1", "u-1")
            )
            assert doc.id == "doc-1"
            fetch.assert_awaited_once_with("doc-1")
            audit_kwargs = audit.call_args.kwargs
            assert audit_kwargs["agent_id"] == "a-1"
            assert audit_kwargs["principal_type"] == "agent"
            assert audit_kwargs["source"] == "mcp"
            assert audit_kwargs["knowledge_base_id"] == "kb-1"


# =============================================================================
# get_document_chunks()
# =============================================================================

class TestGetDocumentChunks:
    @pytest.mark.asyncio
    async def test_permission_denied(self):
        from sage.modules.knowledge.services import knowledge_service as mod
        from sage.modules.knowledge.services.knowledge_service import PermissionDenied

        with patch.object(perm_mod.PermissionService, "can_read_document",
                          new=AsyncMock(return_value=False)):
            with pytest.raises(PermissionDenied):
                await mod.knowledge_service.get_document_chunks(
                    "doc-1", principal=Principal.user("u-1")
                )

    @pytest.mark.asyncio
    async def test_pagination_validation(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "can_read_document",
                          new=AsyncMock(return_value=True)):
            with pytest.raises(ValueError):
                await mod.knowledge_service.get_document_chunks(
                    "doc-1", principal=Principal.user("u-1"), page=0, page_size=20
                )
            with pytest.raises(ValueError):
                await mod.knowledge_service.get_document_chunks(
                    "doc-1", principal=Principal.user("u-1"), page=1, page_size=0
                )
            with pytest.raises(ValueError):
                await mod.knowledge_service.get_document_chunks(
                    "doc-1", principal=Principal.user("u-1"), page=1, page_size=999
                )

    @pytest.mark.asyncio
    async def test_happy_path(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "can_read_document",
                          new=AsyncMock(return_value=True)), \
             patch("sage.modules.knowledge.services.knowledge_service.pool") as mock_pool, \
             patch.object(mod.knowledge_service._audit, "log_event", new=AsyncMock()) as audit:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(side_effect=[
                _fetchall_result([
                    ("c-1", 0, "first", 1, 1, 100),
                    ("c-2", 1, "second", 1, 1, 120),
                ]),
                _fetchone_result((42,)),
            ])
            page = await mod.knowledge_service.get_document_chunks(
                "doc-1", principal=Principal.agent("a-1", "u-1"), page=2, page_size=20
            )
            assert page.total == 42
            assert page.page == 2
            assert page.page_size == 20
            assert len(page.chunks) == 2
            assert page.chunks[0].id == "c-1"
            assert page.chunks[0].content == "first"
            # Audit kwargs: source=mcp, principal_type=agent
            assert audit.call_args.kwargs["source"] == "mcp"
            assert audit.call_args.kwargs["principal_type"] == "agent"


# =============================================================================
# get_download_url()
# =============================================================================

class TestGetDownloadUrl:
    @pytest.mark.asyncio
    async def test_permission_denied(self):
        from sage.modules.knowledge.services import knowledge_service as mod
        from sage.modules.knowledge.services.knowledge_service import PermissionDenied

        with patch.object(perm_mod.PermissionService, "can_read_document",
                          new=AsyncMock(return_value=False)):
            with pytest.raises(PermissionDenied):
                await mod.knowledge_service.get_download_url(
                    "doc-1", principal=Principal.user("u-1")
                )

    @pytest.mark.asyncio
    async def test_not_found(self):
        from sage.modules.knowledge.services import knowledge_service as mod
        from sage.modules.knowledge.services.knowledge_service import ResourceNotFound

        with patch.object(perm_mod.PermissionService, "can_read_document",
                          new=AsyncMock(return_value=True)), \
             patch("sage.modules.knowledge.services.knowledge_service.pool") as mock_pool:
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(None))
            with pytest.raises(ResourceNotFound):
                await mod.knowledge_service.get_download_url(
                    "doc-1", principal=Principal.user("u-1")
                )

    @pytest.mark.asyncio
    async def test_returns_presigned_url(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "can_read_document",
                          new=AsyncMock(return_value=True)), \
             patch("sage.modules.knowledge.services.knowledge_service.pool") as mock_pool, \
             patch("sage.modules.knowledge.services.knowledge_service.cos_storage") as cos, \
             patch.object(mod.knowledge_service._audit, "log_event", new=AsyncMock()):
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchone_result(
                ("storage-key-1", "kb-1", "a.pdf")
            ))
            cos.create_presigned_download_url = AsyncMock(return_value="https://signed.example/a.pdf")
            url = await mod.knowledge_service.get_download_url(
                "doc-1", principal=Principal.user("u-1")
            )
            assert url == "https://signed.example/a.pdf"
            cos.create_presigned_download_url.assert_awaited_once_with("storage-key-1")


# =============================================================================
# list_knowledge_bases()
# =============================================================================

class TestListKnowledgeBases:
    @pytest.mark.asyncio
    async def test_user_delegates_to_legacy(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "get_user_allowed_knowledge_bases",
                          new=AsyncMock(return_value=[
                              {"id": "kb-1", "name": "A", "description": "alpha",
                               "status": "active", "role": "owner", "created_at": "2026-01-01"},
                          ])), \
             patch.object(mod.knowledge_service, "_enrich_kbs_with_stats",
                           new=AsyncMock()) as enrich:
            kbs = await mod.knowledge_service.list_knowledge_bases(
                "ws-1", principal=Principal.user("u-1")
            )
            assert len(kbs) == 1
            assert kbs[0].id == "kb-1"
            assert kbs[0].role == "owner"
            enrich.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_agent_no_accessible_returns_empty(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "list_accessible_kb_ids",
                          new=AsyncMock(return_value=[])):
            kbs = await mod.knowledge_service.list_knowledge_bases(
                "ws-1", principal=Principal.agent("a-1", "u-1")
            )
            assert kbs == []

    @pytest.mark.asyncio
    async def test_agent_queries_active_kbs_in_workspace(self):
        from sage.modules.knowledge.services import knowledge_service as mod

        with patch.object(perm_mod.PermissionService, "list_accessible_kb_ids",
                          new=AsyncMock(return_value=["kb-1", "kb-2"])), \
             patch("sage.modules.knowledge.services.knowledge_service.pool") as mock_pool, \
             patch.object(mod.knowledge_service, "_enrich_kbs_with_stats",
                           new=AsyncMock()):
            mock_conn = _wire_pool(mock_pool)
            mock_conn.execute = AsyncMock(return_value=_fetchall_result([
                ("kb-1", "Alpha", "alpha-desc", "active", "2026-01-01", "2026-01-02"),
                ("kb-2", "Beta", None, "active", "2026-02-01", "2026-02-02"),
            ]))
            kbs = await mod.knowledge_service.list_knowledge_bases(
                "ws-1", principal=Principal.agent("a-1", "u-1")
            )
            assert len(kbs) == 2
            assert kbs[0].id == "kb-1"
            assert kbs[0].role == "agent"
            assert kbs[1].description is None
