"""Add RAG chat messages and citations."""
from alembic import op

revision = "stage5_chat_citations"
down_revision = "stage4_fulltext_search"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE chat_messages (
            id UUID PRIMARY KEY,
            session_id TEXT NOT NULL,
            role VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
            content TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.execute("""
        CREATE TABLE citations (
            id UUID PRIMARY KEY,
            message_id UUID NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
            chunk_id UUID NOT NULL REFERENCES rag_chunks_new(id),
            document_id UUID NOT NULL REFERENCES documents(id),
            knowledge_base_id UUID NOT NULL REFERENCES knowledge_bases(id),
            content TEXT NOT NULL,
            page_start INTEGER DEFAULT 1,
            page_end INTEGER DEFAULT 1,
            score FLOAT DEFAULT 0.0,
            search_type VARCHAR(20) DEFAULT 'vector',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.create_index("idx_chat_messages_session", "chat_messages", ["session_id"])
    op.create_index("idx_citations_message", "citations", ["message_id"])
    op.create_index("idx_citations_chunk", "citations", ["chunk_id"])
    op.create_index("idx_citations_document", "citations", ["document_id"])


def downgrade():
    op.drop_table("citations")
    op.drop_table("chat_messages")
