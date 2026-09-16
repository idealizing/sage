from pathlib import Path

from sage.modules.conversations.schemas import ChatRequest


def test_clean_initial_migration_is_the_only_revision():
    versions = Path(__file__).parents[2] / "migrations" / "versions"
    revisions = sorted(path for path in versions.glob("*.py") if path.name != "__init__.py")
    assert [path.name for path in revisions] == ["0001_initial.py"]


def test_initial_schema_uses_user_tenant_keys():
    migration = (
        Path(__file__).parents[2] / "migrations" / "versions" / "0001_initial.py"
    ).read_text()
    assert "user_id UUID NOT NULL" in migration
    assert "UNIQUE (user_id, document_id, chunk_index)" in migration
    assert "uq_documents_user_sha_active" in migration
    for forbidden in (
        "workspace" + "_id",
        "knowledge_base" + "_id",
        "knowledge_base" + "_ids",
    ):
        assert forbidden not in migration


def test_runtime_sources_have_no_legacy_scope_identifiers():
    backend = Path(__file__).parents[2]
    project = backend.parent
    sources = [backend / "src", project / "frontend" / "src", project / "scripts"]
    forbidden = (
        "workspace" + "_id",
        "knowledge_base" + "_id",
        "knowledge_base" + "_ids",
        "knowledge" + "_bases",
    )
    for source in sources:
        for path in source.rglob("*"):
            if path.suffix not in {".py", ".ts", ".vue", ".js", ".sh"}:
                continue
            content = path.read_text(encoding="utf-8")
            assert not any(identifier in content for identifier in forbidden), path


def test_chat_transport_has_only_the_personal_session_contract():
    assert set(ChatRequest.model_fields) == {"message", "session_id", "images"}
