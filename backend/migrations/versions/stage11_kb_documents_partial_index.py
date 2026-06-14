"""Stage 11 — KB document partial indexes for management aggregations (P1).

Adds:
  - ``ix_documents_kb_created_at`` composite partial index on
    documents(knowledge_base_id, created_at DESC) filtered to
    deleted_at IS NULL. The document list query filters on
    (knowledge_base_id, deleted_at IS NULL) and orders by created_at
    DESC; a composite partial index keeps the index small as
    soft-deleted rows accumulate AND covers the ORDER BY.

Migration is **idempotent**: ``CREATE INDEX IF NOT EXISTS`` /
``DROP INDEX IF EXISTS``. We also drop a prior single-column variant
(``ix_documents_kb_deleted``) in case an earlier iteration of this
migration was applied — both upgrade() and downgrade() handle it.
"""
from alembic import op

revision: str = "stage11_kb_docs_partial_idx"
down_revision: str | None = "stage10_agents_and_audit"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Drop the earlier single-column variant if a prior run applied it.
    op.execute("DROP INDEX IF EXISTS ix_documents_kb_deleted;")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_documents_kb_created_at "
        "ON documents (knowledge_base_id, created_at DESC) "
        "WHERE deleted_at IS NULL;"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_documents_kb_created_at;")
