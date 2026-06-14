"""Unit tests for AgentUpdate.knowledge_scope semantics (P0 #2).

Verifies the Pydantic validator permits the right combinations and rejects
the wrong ones; the actual SQL update behavior is exercised in
``test_mcp_api.py`` (update_agent) and the smoke harness.
"""
import pytest


class TestAgentUpdateScope:
    def test_subset_requires_allowed_kb_ids(self):
        from sage.modules.mcp_server.schemas import AgentUpdate
        with pytest.raises(ValueError, match="non-empty allowed_kb_ids"):
            AgentUpdate(knowledge_scope="subset", allowed_kb_ids=[])

    def test_subset_requires_kb_ids_to_be_present(self):
        from sage.modules.mcp_server.schemas import AgentUpdate
        with pytest.raises(ValueError, match="non-empty allowed_kb_ids"):
            AgentUpdate(knowledge_scope="subset", allowed_kb_ids=None)

    def test_all_does_not_require_kb_ids(self):
        from sage.modules.mcp_server.schemas import AgentUpdate
        u = AgentUpdate(knowledge_scope="all")
        assert u.knowledge_scope == "all"
        assert u.allowed_kb_ids is None  # not required

    def test_subset_with_kb_ids_accepted(self):
        from sage.modules.mcp_server.schemas import AgentUpdate
        from uuid import uuid4
        kb = uuid4()
        u = AgentUpdate(knowledge_scope="subset", allowed_kb_ids=[kb])
        assert u.knowledge_scope == "subset"
        assert u.allowed_kb_ids == [kb]

    def test_no_scope_means_no_change(self):
        from sage.modules.mcp_server.schemas import AgentUpdate
        u = AgentUpdate(name="renamed")
        assert u.knowledge_scope is None
        assert u.allowed_kb_ids is None

    def test_subset_with_kb_ids_only_legacy_path(self):
        """Legacy: caller passes only allowed_kb_ids (no knowledge_scope). Accepted."""
        from sage.modules.mcp_server.schemas import AgentUpdate
        from uuid import uuid4
        kb = uuid4()
        u = AgentUpdate(allowed_kb_ids=[kb])
        assert u.knowledge_scope is None
        assert u.allowed_kb_ids == [kb]
