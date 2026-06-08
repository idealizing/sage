"""Add audit_events table for security logging (Stage 7)"""
from alembic import op

# revision identifiers
revision = 'stage7_audit_security'
down_revision = 'stage5_chat_citations'
branch_labels = None
depends_on = None


def upgrade():
    # Create audit_events table
    op.execute("""
        CREATE TABLE IF NOT EXISTS audit_events (
            id UUID PRIMARY KEY,
            event_type VARCHAR(50) NOT NULL,
            user_id UUID,
            workspace_id UUID,
            knowledge_base_id UUID,
            resource_id UUID,
            action VARCHAR(255),
            details TEXT,
            ip_address VARCHAR(45),
            user_agent VARCHAR(500),
            success BOOLEAN DEFAULT TRUE,
            created_at TIMESTAMP NOT NULL DEFAULT NOW()
        )
    """)

    # Create indexes for common queries
    op.execute("CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_events(user_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_audit_workspace ON audit_events(workspace_id)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_audit_event_type ON audit_events(event_type)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at)")
    op.execute("CREATE INDEX IF NOT EXISTS idx_audit_user_created ON audit_events(user_id, created_at)")


def downgrade():
    op.execute("DROP INDEX IF EXISTS idx_audit_user_created")
    op.execute("DROP INDEX IF EXISTS idx_audit_created")
    op.execute("DROP INDEX IF EXISTS idx_audit_event_type")
    op.execute("DROP INDEX IF EXISTS idx_audit_workspace")
    op.execute("DROP INDEX IF EXISTS idx_audit_user")
    op.execute("DROP TABLE IF EXISTS audit_events")