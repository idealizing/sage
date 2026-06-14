"""RAG pgvector migration: convert rag_chunks_new.embedding from JSONB to halfvec(1024)

Bug B fix:
- Old: JSONB column storing JSON-string serialized vectors; SQL queries used
  ``embedding::float[]`` which PostgreSQL cannot coerce from jsonb, breaking every
  vector search and chat-rag call.
- New: pgvector ``halfvec(1024)`` column with HNSW cosine index. Uses the native
  ``<=>`` cosine distance operator for retrieval.

Revision chain:
- down_revision = stage7_audit_security (latest before this one)
- No data backfill required — rag_chunks_new is empty in production as of
  2026-06-13. If any rows exist, see "Backfill" section in this file.
"""
from alembic import op
import sqlalchemy as sa

revision: str = "stage8_rag_pgvector"
down_revision: str | None = "stage7_audit_security"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # pgvector extension is already enabled in production (verified 2026-06-13),
    # but CREATE EXTENSION IF NOT EXISTS makes this migration idempotent on
    # fresh environments.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # The embedding column is currently JSONB. rag_chunks_new is empty in
    # production (verified 2026-06-13: 0 rows), so we can drop and recreate
    # rather than migrate data in place. If a future environment has rows,
    # see the Backfill section at the bottom of this file.
    op.execute("ALTER TABLE rag_chunks_new DROP COLUMN embedding")
    op.execute(
        "ALTER TABLE rag_chunks_new "
        "ADD COLUMN embedding halfvec(1024)"
    )

    # HNSW index for cosine distance. m=16 and ef_construction=64 are the
    # pgvector defaults — a good starting point for ~100K chunk corpora.
    # For larger corpora consider tuning ef_construction=128.
    op.execute(
        "CREATE INDEX idx_rag_chunks_embedding_hnsw "
        "ON rag_chunks_new "
        "USING hnsw (embedding halfvec_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_rag_chunks_embedding_hnsw")
    op.execute("ALTER TABLE rag_chunks_new DROP COLUMN embedding")
    op.execute(
        "ALTER TABLE rag_chunks_new ADD COLUMN embedding JSONB"
    )


# --- Backfill (only needed if rag_chunks_new is non-empty when this runs) ---
#
# If you must run this migration on an environment with existing rows, do NOT
# drop the column blindly. Instead, replace the upgrade() body with:
#
#   op.execute("ALTER TABLE rag_chunks_new ADD COLUMN embedding_vec halfvec(1024)")
#   op.execute("""
#       UPDATE rag_chunks_new
#       SET embedding_vec = (
#           SELECT halfvec(ARRAY(
#               SELECT (jsonb_array_elements_text(embedding::jsonb))::float8
#           ))
#       )
#       WHERE embedding IS NOT NULL
#   """)
#   op.execute("ALTER TABLE rag_chunks_new DROP COLUMN embedding")
#   op.execute("ALTER TABLE rag_chunks_new RENAME COLUMN embedding_vec TO embedding")
#   op.execute("ALTER TABLE rag_chunks_new ALTER COLUMN embedding SET NOT NULL")
#   op.execute("""
#       CREATE INDEX idx_rag_chunks_embedding_hnsw
#       ON rag_chunks_new
#       USING hnsw (embedding halfvec_cosine_ops)
#       WITH (m = 16, ef_construction = 64)
#   """)
#
# Note: this assumes the legacy JSONB stores a JSON *string* of the form
# '[0.1,0.2,...]'. If it stores a real JSON array (no surrounding quotes),
# use ``embedding`` directly instead of ``embedding::jsonb``.