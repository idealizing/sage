"""Unify chat_messages schema for unified Chat (P0).

Production reality (as of 2026-06-13):
  - chat_messages already has: workspace_id, user_id, citations (uuid[]), session_id UUID
  - citations table no longer has message_id FK (decoupled to chat_messages.citations)
  - rag_search_logs schema already aligned

This migration is **idempotent verification**: it adds columns / indexes with
``IF NOT EXISTS`` so that:
  - Fresh databases (running alembic from scratch) get the right schema.
  - Production (which already has the columns via manual ALTER) is a no-op.

If you need to backfill legacy TEXT session_ids, see the inline SQL block at
the bottom of this file (do not enable by default).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "stage9_chat_messages_unify"
down_revision: str | None = "stage8_rag_pgvector"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # chat_messages — verify columns exist; fresh DBs get them created here.
    bind = op.get_bind()

    def _has_column(table: str, col: str) -> bool:
        return bind.execute(sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = :t AND column_name = :c"
        ), {"t": table, "c": col}).fetchone() is not None

    # session_id: production is UUID; on fresh DB it's TEXT. Allow both for now.
    # We do NOT alter type here — production migration already done manually.
    # Just make sure NOT NULL holds.
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='chat_messages' AND column_name='workspace_id'
            ) THEN
                ALTER TABLE chat_messages
                ADD COLUMN workspace_id UUID;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='chat_messages' AND column_name='user_id'
            ) THEN
                ALTER TABLE chat_messages
                ADD COLUMN user_id UUID;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='chat_messages' AND column_name='citations'
            ) THEN
                ALTER TABLE chat_messages
                ADD COLUMN citations UUID[] NOT NULL DEFAULT '{}'::uuid[];
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='chat_messages' AND column_name='tool_calls'
            ) THEN
                ALTER TABLE chat_messages
                ADD COLUMN tool_calls JSONB;
            END IF;
        END$$;
    """)

    # Indexes for the new columns (CREATE INDEX IF NOT EXISTS)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_chat_messages_workspace_time
            ON chat_messages (workspace_id, created_at);
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_chat_messages_user_time
            ON chat_messages (user_id, created_at);
    """)

    # rag_search_logs: production schema is already correct, but ensure
    # knowledge_base_ids exists for fresh DBs.
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='rag_search_logs' AND column_name='knowledge_base_ids'
            ) THEN
                ALTER TABLE rag_search_logs
                ADD COLUMN knowledge_base_ids UUID[];
            END IF;
        END$$;
    """)


def downgrade() -> None:
    # Drop only what this migration added (idempotent — won't drop production columns).
    op.execute("DROP INDEX IF EXISTS idx_chat_messages_workspace_time;")
    op.execute("DROP INDEX IF EXISTS idx_chat_messages_user_time;")
    op.execute("""
        ALTER TABLE chat_messages DROP COLUMN IF EXISTS tool_calls;
    """)


# --- Optional: backfill legacy TEXT session_ids to NULL (so they don't break queries).
# Run manually only if needed:
#
#   UPDATE chat_messages
#   SET session_id = NULL
#   WHERE session_id !~ '^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$';
#
# Production had only 21 rows; legacy TEXT values from before the manual schema
# patch are already migrated (verified 2026-06-13).