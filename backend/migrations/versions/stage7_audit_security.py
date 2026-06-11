"""Add audit events for security logging."""
from alembic import op

revision = "stage7_audit_security"
down_revision = "stage5_chat_citations"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE audit_events (
            id UUID PRIMARY KEY,
            user_id UUID REFERENCES users(id),
            workspace_id UUID REFERENCES workspaces(id),
            knowledge_base_id UUID REFERENCES knowledge_bases(id),
            action TEXT NOT NULL,
            resource_type TEXT NOT NULL,
            resource_id UUID,
            details JSONB,
            ip_address TEXT,
            user_agent TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.create_index("ix_audit_event_user_time", "audit_events", ["user_id", "created_at"])
    op.create_index("ix_audit_event_workspace_time", "audit_events", ["workspace_id", "created_at"])


def downgrade():
    op.drop_table("audit_events")
