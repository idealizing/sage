"""Initial Sage schema for user-scoped personal knowledge.

This is an intentionally clean baseline.  It is meant for a new database;
legacy scoped installations are reset out of band.
"""

from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.execute(
        """
        CREATE TABLE users (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            display_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'suspended')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE TABLE refresh_tokens (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            revoked_at TIMESTAMPTZ
        );
        CREATE INDEX ix_refresh_tokens_user ON refresh_tokens (user_id);

        CREATE TABLE documents (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            filename TEXT NOT NULL,
            file_type TEXT NOT NULL,
            mime_type TEXT,
            file_size BIGINT NOT NULL CHECK (file_size >= 0),
            sha256 TEXT NOT NULL,
            storage_provider TEXT NOT NULL DEFAULT 'cos',
            storage_key TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued'
                CHECK (status IN (
                    'uploading', 'queued', 'parsing', 'chunking', 'embedding',
                    'ready', 'failed', 'deleting', 'deleted'
                )),
            current_revision_id UUID,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            deleted_at TIMESTAMPTZ
        );
        CREATE UNIQUE INDEX uq_documents_user_sha_active
            ON documents (user_id, sha256) WHERE deleted_at IS NULL;
        CREATE INDEX ix_documents_user_created
            ON documents (user_id, created_at DESC) WHERE deleted_at IS NULL;
        CREATE INDEX ix_documents_user_status
            ON documents (user_id, status) WHERE deleted_at IS NULL;

        CREATE TABLE document_revisions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            revision_number INTEGER NOT NULL CHECK (revision_number > 0),
            parser_version TEXT,
            chunker_version TEXT,
            embedding_model TEXT,
            embedding_dimensions INTEGER,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'processing', 'ready', 'failed')),
            error_code TEXT,
            error_message TEXT,
            page_count INTEGER,
            chunk_count INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            completed_at TIMESTAMPTZ,
            UNIQUE (document_id, revision_number)
        );
        ALTER TABLE documents
            ADD CONSTRAINT fk_documents_current_revision
            FOREIGN KEY (current_revision_id)
            REFERENCES document_revisions(id) ON DELETE SET NULL;
        CREATE INDEX ix_revisions_document
            ON document_revisions (document_id, revision_number DESC);

        CREATE TABLE document_sections (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            revision_id UUID NOT NULL REFERENCES document_revisions(id) ON DELETE CASCADE,
            section_index INTEGER NOT NULL,
            section_type TEXT NOT NULL,
            title TEXT,
            content TEXT NOT NULL,
            page_start INTEGER,
            page_end INTEGER,
            section_path JSONB,
            extra_metadata JSONB,
            UNIQUE (revision_id, section_index)
        );

        CREATE TABLE rag_chunks (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            revision_id UUID NOT NULL REFERENCES document_revisions(id) ON DELETE CASCADE,
            document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            context_content TEXT,
            page_start INTEGER,
            page_end INTEGER,
            section_path JSONB,
            extra_metadata JSONB,
            embedding halfvec(1024),
            search_text TEXT,
            search_vector TSVECTOR GENERATED ALWAYS AS
                (to_tsvector('simple', COALESCE(search_text, ''))) STORED,
            token_count INTEGER,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (user_id, document_id, chunk_index)
        );
        CREATE INDEX ix_rag_chunks_user_document
            ON rag_chunks (user_id, document_id, chunk_index);
        CREATE INDEX ix_rag_chunks_embedding_hnsw
            ON rag_chunks USING hnsw (embedding halfvec_cosine_ops)
            WITH (m = 16, ef_construction = 64);
        CREATE INDEX ix_rag_chunks_search_vector
            ON rag_chunks USING gin (search_vector);
        CREATE INDEX ix_rag_chunks_search_text_trgm
            ON rag_chunks USING gin (search_text gin_trgm_ops);

        CREATE TABLE rag_jobs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            job_type TEXT NOT NULL CHECK (job_type IN ('ingest', 'reindex', 'delete')),
            document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
            revision_id UUID REFERENCES document_revisions(id) ON DELETE SET NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'running', 'succeeded', 'failed', 'dead')),
            priority INTEGER NOT NULL DEFAULT 0,
            attempt_count INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            available_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            locked_by TEXT,
            locked_until TIMESTAMPTZ,
            progress INTEGER NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 100),
            current_stage TEXT,
            error_code TEXT,
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            started_at TIMESTAMPTZ,
            finished_at TIMESTAMPTZ
        );
        CREATE INDEX ix_rag_jobs_claim
            ON rag_jobs (status, available_at, priority DESC);
        CREATE INDEX ix_rag_jobs_document ON rag_jobs (document_id);

        CREATE TABLE chat_messages (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system', 'tool')),
            content TEXT NOT NULL,
            citations UUID[] NOT NULL DEFAULT '{}',
            citation_details JSONB NOT NULL DEFAULT '[]'::jsonb,
            tool_calls JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX ix_chat_messages_user_session
            ON chat_messages (user_id, session_id, created_at);
        CREATE INDEX ix_chat_messages_user_time
            ON chat_messages (user_id, created_at DESC);

        CREATE TABLE agents (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            owner_user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            description TEXT,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'suspended')),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX ix_agents_owner ON agents (owner_user_id, created_at DESC);
        CREATE UNIQUE INDEX uq_agents_owner_name ON agents (owner_user_id, lower(name));

        CREATE TABLE agent_api_keys (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            agent_id UUID NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            key_prefix TEXT NOT NULL,
            key_hash TEXT NOT NULL UNIQUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            last_used_at TIMESTAMPTZ,
            expires_at TIMESTAMPTZ,
            revoked_at TIMESTAMPTZ
        );
        CREATE INDEX ix_agent_api_keys_live
            ON agent_api_keys (agent_id, revoked_at, expires_at);
        CREATE INDEX ix_agent_api_keys_prefix ON agent_api_keys (key_prefix);

        CREATE TABLE audit_events (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID REFERENCES users(id) ON DELETE SET NULL,
            agent_id UUID REFERENCES agents(id) ON DELETE SET NULL,
            principal_type TEXT NOT NULL DEFAULT 'user',
            source TEXT NOT NULL DEFAULT 'web',
            action TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id UUID,
            details JSONB,
            ip_address TEXT,
            user_agent TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX ix_audit_user_time ON audit_events (user_id, created_at DESC);
        CREATE INDEX ix_audit_agent_time ON audit_events (agent_id, created_at DESC);

        CREATE TABLE rag_search_logs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            agent_id UUID REFERENCES agents(id) ON DELETE SET NULL,
            session_id UUID,
            source TEXT NOT NULL DEFAULT 'web',
            query TEXT NOT NULL,
            vector_results INTEGER,
            text_results INTEGER,
            final_results INTEGER,
            retrieval_time_ms INTEGER,
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX ix_rag_search_user_time
            ON rag_search_logs (user_id, created_at DESC);
        CREATE INDEX ix_rag_search_agent_time
            ON rag_search_logs (agent_id, created_at DESC);
        """
    )


def downgrade() -> None:
    for table in (
        "rag_search_logs",
        "audit_events",
        "agent_api_keys",
        "agents",
        "chat_messages",
        "rag_jobs",
        "rag_chunks",
        "document_sections",
        "document_revisions",
        "documents",
        "refresh_tokens",
        "users",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")
