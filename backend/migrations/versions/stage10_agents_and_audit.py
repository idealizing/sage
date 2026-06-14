"""Stage 10 — Agents, API keys, and audit columns for external MCP access (P1).

Adds:
  - ``agents`` table (named external agent bound to a (user, workspace, allowed_kb_subset))
  - ``agent_api_keys`` table (opaque tokens, hashed at rest)
  - ``audit_events.agent_id``, ``principal_type``, ``source`` columns
  - ``rag_search_logs.agent_id``, ``source`` columns

Migration is **idempotent**: new tables use ``CREATE TABLE IF NOT EXISTS``,
column additions use ``DO $$ ... $$`` blocks. Production (which may have
been pre-staged via manual ALTER) is a no-op when run again.
"""
from alembic import op

revision: str = "stage10_agents_and_audit"
down_revision: str | None = "stage9_chat_messages_unify"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # 1. agents table — a named external agent bound to (user, workspace, allowed KBs)
    op.execute("""
        CREATE TABLE IF NOT EXISTS agents (
            id              UUID PRIMARY KEY,
            name            TEXT NOT NULL,
            description     TEXT,
            owner_user_id   UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            workspace_id    UUID NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            allowed_kb_ids  UUID[],
            status          TEXT NOT NULL DEFAULT 'active',
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_agents_workspace ON agents (workspace_id);")
    op.execute("CREATE INDEX IF NOT EXISTS ix_agents_owner     ON agents (owner_user_id);")
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_agents_workspace_name
            ON agents (workspace_id, name);
    """)

    # 2. agent_api_keys table — opaque tokens, hashed at rest; plaintext only at creation
    op.execute("""
        CREATE TABLE IF NOT EXISTS agent_api_keys (
            id            UUID PRIMARY KEY,
            agent_id      UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            key_hash      TEXT NOT NULL,
            key_prefix    TEXT NOT NULL,
            name          TEXT NOT NULL,
            created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            last_used_at  TIMESTAMPTZ,
            expires_at    TIMESTAMPTZ,
            revoked_at    TIMESTAMPTZ
        );
    """)
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_agent_api_keys_hash
            ON agent_api_keys (key_hash);
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_agent_api_keys_agent_live
            ON agent_api_keys (agent_id) WHERE revoked_at IS NULL;
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_agent_api_keys_agent_prefix
            ON agent_api_keys (key_prefix);
    """)

    # 3. audit_events: add agent_id / principal_type / source columns
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='audit_events' AND column_name='agent_id'
            ) THEN
                ALTER TABLE audit_events
                    ADD COLUMN agent_id UUID REFERENCES agents(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='audit_events' AND column_name='principal_type'
            ) THEN
                ALTER TABLE audit_events
                    ADD COLUMN principal_type TEXT NOT NULL DEFAULT 'user'
                    CHECK (principal_type IN ('user', 'agent'));
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='audit_events' AND column_name='source'
            ) THEN
                ALTER TABLE audit_events
                    ADD COLUMN source TEXT NOT NULL DEFAULT 'web'
                    CHECK (source IN ('web', 'chat', 'mcp'));
            END IF;
        END$$;
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_audit_event_agent_time
            ON audit_events (agent_id, created_at);
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_audit_event_source
            ON audit_events (source, created_at);
    """)

    # 4. rag_search_logs: add agent_id / source columns
    op.execute("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='rag_search_logs' AND column_name='agent_id'
            ) THEN
                ALTER TABLE rag_search_logs
                    ADD COLUMN agent_id UUID REFERENCES agents(id);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_name='rag_search_logs' AND column_name='source'
            ) THEN
                ALTER TABLE rag_search_logs
                    ADD COLUMN source TEXT NOT NULL DEFAULT 'web'
                    CHECK (source IN ('web', 'chat', 'mcp'));
            END IF;
        END$$;
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_search_log_agent_time
            ON rag_search_logs (agent_id, created_at);
    """)


def downgrade() -> None:
    # Drop in reverse dependency order.

    # rag_search_logs: drop column-level objects we added
    op.execute("DROP INDEX IF EXISTS ix_search_log_agent_time;")
    op.execute("ALTER TABLE rag_search_logs DROP COLUMN IF EXISTS source;")
    op.execute("ALTER TABLE rag_search_logs DROP COLUMN IF EXISTS agent_id;")

    # audit_events: same
    op.execute("DROP INDEX IF EXISTS ix_audit_event_source;")
    op.execute("DROP INDEX IF EXISTS ix_audit_event_agent_time;")
    op.execute("ALTER TABLE audit_events DROP COLUMN IF EXISTS source;")
    op.execute("ALTER TABLE audit_events DROP COLUMN IF EXISTS principal_type;")
    op.execute("ALTER TABLE audit_events DROP COLUMN IF EXISTS agent_id;")

    # agent_api_keys: index → table
    op.execute("DROP INDEX IF EXISTS uq_agent_api_keys_hash;")
    op.execute("DROP INDEX IF EXISTS ix_agent_api_keys_agent_live;")
    op.execute("DROP INDEX IF EXISTS ix_agent_api_keys_agent_prefix;")
    op.execute("DROP TABLE IF EXISTS agent_api_keys;")

    # agents: index → table
    op.execute("DROP INDEX IF EXISTS uq_agents_workspace_name;")
    op.execute("DROP INDEX IF EXISTS ix_agents_workspace;")
    op.execute("DROP INDEX IF EXISTS ix_agents_owner;")
    op.execute("DROP TABLE IF EXISTS agents;")
