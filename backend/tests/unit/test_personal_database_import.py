"""Safety checks for the separate-database deployment import."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "personal_database_import",
    Path(__file__).parents[2] / "scripts" / "import_personal_database.py",
)
importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)


def source():
    data = {table: [] for table in importer.TABLES}
    data["users"] = [{"id": "u1"}, {"id": "u2"}]
    data["documents"] = [{
        "id": "d1", "created_by": "u1", "current_revision_id": "r1",
        "status": "ready", "filename": "guide.md",
    }]
    data["document_revisions"] = [{"id": "r1", "document_id": "d1", "status": "ready"}]
    data["rag_chunks_new"] = [{
        "id": "c1", "document_id": "d1", "revision_id": "r1",
        "content": "Preserved evidence", "page_start": 1, "page_end": 1,
    }]
    return data


def test_import_rejects_cross_user_citations():
    data = source()
    data["chat_messages"] = [{"user_id": "u2", "citations": ["c1"]}]
    with pytest.raises(ValueError, match="matching owner chunk"):
        importer.transform(data)


def test_import_rejects_unknown_document_and_memory_owners():
    data = source()
    data["documents"][0]["created_by"] = "missing"
    with pytest.raises(ValueError, match="valid creator"):
        importer.transform(data)
    data = source()
    data["store"] = [{"prefix": "memories.user.missing"}]
    with pytest.raises(ValueError, match="personal owner"):
        importer.transform(data)


def test_duplicate_sections_keep_all_content_and_original_indexes():
    data = source()
    data["document_sections"] = [
        {"id": "s1", "revision_id": "r1", "section_index": 0, "content": "first", "extra_metadata": {"kind": "page"}},
        {"id": "s2", "revision_id": "r1", "section_index": 0, "content": "second", "extra_metadata": None},
    ]
    result, _ = importer.transform(data)
    sections = result["document_sections"]
    assert {section["content"] for section in sections} == {"first", "second"}
    assert {section["section_index"] for section in sections} == {0, 1}
    assert all(section["extra_metadata"]["legacy_section_index"] == 0 for section in sections)
    assert sections[0]["extra_metadata"]["kind"] == "page"
    assert data["document_sections"][1]["section_index"] == 0


def test_agent_name_collision_keeps_both_identities_and_key_bindings():
    data = source()
    data["agents"] = [
        {"id": "a1", "owner_user_id": "u1", "name": "Claude", "created_at": "2026-01-01"},
        {"id": "a2", "owner_user_id": "u1", "name": "claude", "created_at": "2026-01-02"},
    ]
    data["agent_api_keys"] = [{"id": "k1", "agent_id": "a1"}, {"id": "k2", "agent_id": "a2"}]
    result, renames = importer.transform(data)
    assert {agent["id"] for agent in result["agents"]} == {"a1", "a2"}
    assert len({agent["name"].lower() for agent in result["agents"]}) == 2
    assert result["agent_api_keys"] == data["agent_api_keys"]
    assert len(renames) == 1
