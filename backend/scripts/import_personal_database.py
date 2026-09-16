"""Copy a legacy Sage database into a separately initialized personal database.

The source is read-only. The target must have the clean baseline and no user
data. Dry-run is the default; --apply commits one transaction. Old databases
and COS objects are never deleted. Run with the production SAGE_ENV_FILE.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb

from sage.core.settings import settings


TABLES = (
    "users", "refresh_tokens", "documents", "document_revisions",
    "document_sections", "rag_chunks_new", "rag_jobs", "chat_messages",
    "agents", "agent_api_keys", "audit_events", "rag_search_logs",
    "store", "store_vectors",
)


def fingerprint(rows: list[dict]) -> str:
    canonical = sorted(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in rows)
    return hashlib.sha256("\n".join(canonical).encode()).hexdigest()


def snapshot(source) -> dict[str, list[dict]]:
    return {
        table: [row[0] for row in source.execute(
            sql.SQL("SELECT to_jsonb(t) FROM {} t").format(sql.Identifier(table))
        ).fetchall()]
        for table in TABLES
    }


def transform(original: dict[str, list[dict]]) -> tuple[dict, list[dict]]:
    data = copy.deepcopy(original)
    users = {row["id"] for row in data["users"]}
    documents = {row["id"]: row for row in data["documents"]}
    revisions = {row["id"]: row for row in data["document_revisions"]}
    for document in documents.values():
        if document["created_by"] not in users:
            raise ValueError("document has no valid creator; manual owner mapping required")
        document["user_id"] = document["created_by"]
    for revision in revisions.values():
        if revision["status"] not in {"pending", "processing", "ready", "failed"}:
            document = documents[revision["document_id"]]
            revision["status"] = "failed" if document["status"] == "failed" else "processing"
    # The old parser could reuse section indexes within a revision. Preserve
    # every section and its original index while assigning a unique sequence.
    sections_by_revision: dict[str, list[dict]] = {}
    for section in data["document_sections"]:
        sections_by_revision.setdefault(section["revision_id"], []).append(section)
    for sections in sections_by_revision.values():
        if len({section["section_index"] for section in sections}) == len(sections):
            continue
        for index, section in enumerate(sorted(
            sections, key=lambda row: (row["section_index"], row["id"])
        )):
            section["extra_metadata"] = {
                **(section["extra_metadata"] or {}),
                "legacy_section_index": section["section_index"],
            }
            section["section_index"] = index
    chunks = data.pop("rag_chunks_new")
    for chunk in chunks:
        document = documents[chunk["document_id"]]
        if document["current_revision_id"] != chunk["revision_id"]:
            raise ValueError("historical chunks need explicit archive mapping")
        chunk["user_id"] = document["user_id"]
    data["rag_chunks"] = chunks
    chunk_by_id = {row["id"]: row for row in chunks}
    for message in data["chat_messages"]:
        details = []
        for chunk_id in message["citations"]:
            chunk = chunk_by_id.get(chunk_id)
            if chunk is None or chunk["user_id"] != message["user_id"]:
                raise ValueError("citation has no matching owner chunk")
            details.append({
                "chunk_id": chunk_id,
                "document_id": chunk["document_id"],
                "source": documents[chunk["document_id"]]["filename"],
                "content": chunk["content"][:600],
                "page_start": chunk["page_start"],
                "page_end": chunk["page_end"],
                "score": 0,
            })
        message["citation_details"] = details
    renames = []
    used_names = set()
    for agent in sorted(data["agents"], key=lambda row: (row["created_at"], row["id"])):
        owner = agent["owner_user_id"]
        old_name = agent["name"]
        if (owner, old_name.lower()) in used_names:
            agent["name"] = f"{old_name} (imported {agent['id'][:8]})"
            renames.append({"id": agent["id"], "before": old_name, "after": agent["name"]})
        if (owner, agent["name"].lower()) in used_names:
            raise ValueError("could not resolve duplicate Agent names")
        used_names.add((owner, agent["name"].lower()))
    for event in data["audit_events"]:
        context = {key: event[key] for key in ("workspace_id", "knowledge_base_id") if event.get(key)}
        if context:
            event["details"] = {**(event["details"] or {}), "legacy_context": context}
        event["principal_type"] = event.get("principal_type") or ("agent" if event.get("agent_id") else "user")
        event["source"] = event.get("source") or "web"
    for log in data["rag_search_logs"]:
        log["source"] = log.get("source") or "web"
    for memory in data["store"]:
        if memory["prefix"] not in {f"memories.user.{user_id}" for user_id in users}:
            raise ValueError("memory has no matching personal owner")
    return data, renames


def insert_rows(target, table: str, rows: list[dict]) -> None:
    columns = [row[0] for row in target.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name=%s AND is_generated='NEVER' "
        "ORDER BY ordinal_position", (table,),
    )]
    if not columns:
        raise ValueError(f"target table missing: {table}")
    names = sql.SQL(", ").join(map(sql.Identifier, columns))
    statement = sql.SQL(
        "INSERT INTO {} ({}) SELECT {} FROM jsonb_populate_record(NULL::{}, %s)"
    ).format(sql.Identifier(table), names, names, sql.Identifier(table))
    for row in rows:
        target.execute(statement, (Jsonb({column: row.get(column) for column in columns}),))


def import_data(target, data: dict[str, list[dict]]) -> None:
    for table in data:
        if target.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))).fetchone()[0]:
            raise ValueError(f"target contains data: {table}; refusing to overwrite")
    pointers = {row["id"]: row["current_revision_id"] for row in data["documents"]}
    for table in ("users", "refresh_tokens", "documents", "document_revisions", "document_sections"):
        rows = data[table]
        if table == "documents":
            rows = [{**row, "current_revision_id": None} for row in rows]
        insert_rows(target, table, rows)
    for document_id, revision_id in pointers.items():
        target.execute("UPDATE documents SET current_revision_id=%s WHERE id=%s", (revision_id, document_id))
    for table in ("rag_chunks", "rag_jobs", "chat_messages", "agents", "agent_api_keys",
                  "audit_events", "rag_search_logs", "store", "store_vectors"):
        insert_rows(target, table, data[table])
    # Compare every imported field, including hashes, COS keys, text, citations,
    # timestamps and vectors. jsonb casts normalize PostgreSQL representations.
    for table, expected_rows in data.items():
        columns = [row[0] for row in target.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='public' "
            "AND table_name=%s AND is_generated='NEVER' ORDER BY ordinal_position", (table,),
        )]
        query = sql.SQL("SELECT to_jsonb(t) - 'search_vector' FROM {} t").format(sql.Identifier(table))
        actual = [row[0] for row in target.execute(query)]
        expected = []
        for row in expected_rows:
            query = sql.SQL("SELECT to_jsonb(t) - 'search_vector' FROM jsonb_populate_record(NULL::{}, %s) t").format(sql.Identifier(table))
            expected.append(target.execute(query, (Jsonb({column: row.get(column) for column in columns}),)).fetchone()[0])
        if fingerprint(actual) != fingerprint(expected):
            raise ValueError(f"imported content verification failed: {table}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-db", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--check-source", action="store_true")
    args = parser.parse_args()
    source_db = conninfo_to_dict(settings.database_url)["dbname"]
    if source_db == args.target_db:
        raise ValueError("source and target must be different databases")
    with psycopg.connect(settings.database_url) as source:
        source.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        raw = snapshot(source)
        hashes = {table: fingerprint(rows) for table, rows in raw.items()}
        if args.check_source:
            prior = json.loads(args.report.read_text())
            if prior["source_db"] != source_db or prior["source_hashes"] != hashes:
                raise ValueError("source changed since import; create another fresh target before cutover")
            print("Source snapshot unchanged; cutover may proceed")
            return
        data, renames = transform(raw)
        report = {
            "source_db": source_db, "target_db": args.target_db,
            "source_hashes": hashes, "counts": {key: len(value) for key, value in data.items()},
            "agent_renames": renames, "applied": args.apply,
        }
        with psycopg.connect(make_conninfo(settings.database_url, dbname=args.target_db)) as target:
            revision = target.execute("SELECT version_num FROM alembic_version").fetchall()
            if revision != [("0001_initial",)]:
                raise ValueError("target must already have the clean 0001_initial baseline")
            import_data(target, data)
            if not args.apply:
                target.rollback()
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        args.report.chmod(0o600)
        print(json.dumps({key: value for key, value in report.items() if key != "source_hashes"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
