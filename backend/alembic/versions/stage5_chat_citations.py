"""Add chat_messages and citations tables for Phase 5"""
from alembic import op

# revision identifiers
revision = 'stage5_chat_citations'
down_revision = 'stage4_fulltext_search'
branch_labels = None
depends_on = None


def upgrade():
    # Create chat_messages table
    op.execute("""
        CREATE TABLE IF NOT EXISTS chat_messages (
            id UUID PRIMARY KEY,
            session_id UUID NOT NULL,
            role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
            content TEXT NOT NULL,
            extra_metadata JSONB,
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        )
    """)

    # Create citations table
    op.execute("""
        CREATE TABLE IF NOT EXISTS citations (
            id UUID PRIMARY KEY,
            message_id UUID NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
            chunk_id UUID NOT NULL,
            document_id UUID NOT NULL,
            knowledge_base_id UUID NOT NULL,
            content TEXT NOT NULL,
            page_start INTEGER DEFAULT 1,
            page_end INTEGER DEFAULT 1,
            score FLOAT DEFAULT 0.0,
            search_type VARCHAR(20) DEFAULT 'vector',
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        )
    """)

    # Create indexes
    op.execute("CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_citations_message ON citations(message_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_citations_chunk ON citations(chunk_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_citations_document ON citations(document_id)")


def downgrade():
    op.execute("DROP INDEX IF EXISTS idx_citations_document")
    op.execute("DROP INDEX IF EXISTS idx_citations_chunk")
    op.execute("DROP INDEX IF EXISTS idx_citations_message")
    op.execute("DROP INDEX IF EXISTS idx_chat_messages_session")
    op.execute("DROP TABLE IF EXISTS citations")
    op.execute("DROP TABLE IF EXISTS chat_messages")