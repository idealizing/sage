"""Add full-text search index for Chinese"""
from alembic import op

# revision identifiers
revision = 'stage4_fulltext_search'
down_revision = '2fd9fffa9f16'
branch_labels = None
depends_on = None


def upgrade():
    # Create pg_trgm extension for trigram similarity (supports Chinese)
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # Create GIN index for full-text search on search_text column
    # Using pg_trgm for trigram similarity (supports Chinese)
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_rag_chunks_search_text_gin
        ON rag_chunks_new
        USING gin(search_text gin_trgm_ops)
    """)

    # Create GIN index for search_text with explicit text search configuration
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_rag_chunks_search_text_tsvector
        ON rag_chunks_new
        USING gin(to_tsvector('simple', search_text))
    """)

    # Create index on knowledge_base_id for filtering
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_rag_chunks_kb_id
        ON rag_chunks_new(knowledge_base_id)
    """)

    # Create composite index for common queries
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_rag_chunks_kb_document
        ON rag_chunks_new(knowledge_base_id, document_id)
    """)


def downgrade():
    op.execute("DROP INDEX IF EXISTS idx_rag_chunks_kb_document")
    op.execute("DROP INDEX IF EXISTS idx_rag_chunks_kb_id")
    op.execute("DROP INDEX IF EXISTS idx_rag_chunks_search_text_tsvector")
    op.execute("DROP INDEX IF EXISTS idx_rag_chunks_search_text_gin")