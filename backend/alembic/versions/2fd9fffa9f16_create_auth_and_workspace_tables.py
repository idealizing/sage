"""create auth and workspace tables

Revision ID: 2fd9fffa9f16
Revises:
Create Date: 2026-06-08 23:48:29.987788

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '2fd9fffa9f16'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create auth and workspace tables (Phase 1)"""
    # Users table
    op.create_table('users',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('username', sa.Text(), nullable=False),
        sa.Column('password_hash', sa.Text(), nullable=False),
        sa.Column('display_name', sa.Text(), nullable=False),
        sa.Column('status', sa.Text(), nullable=True, server_default='active'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_users_username'), 'users', ['username'], unique=True)

    # Refresh tokens table
    op.create_table('refresh_tokens',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('token_hash', sa.Text(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )

    # Workspaces table
    op.create_table('workspaces',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('slug', sa.Text(), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_workspaces_slug'), 'workspaces', ['slug'], unique=True)

    # Workspace members table
    op.create_table('workspace_members',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('role', sa.Text(), nullable=False, server_default='member'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'user_id', name='uq_workspace_member')
    )
    op.create_index('ix_workspace_member_workspace_user', 'workspace_members', ['workspace_id', 'user_id'], unique=False)

    # Knowledge bases table
    op.create_table('knowledge_bases',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('status', sa.Text(), nullable=True, server_default='active'),
        sa.Column('created_by', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'name', name='uq_kb_workspace_name')
    )
    op.create_index('ix_kb_workspace_id', 'knowledge_bases', ['workspace_id'], unique=False)

    # Knowledge base members table
    op.create_table('knowledge_base_members',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('knowledge_base_id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('role', sa.Text(), nullable=False, server_default='viewer'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['knowledge_base_id'], ['knowledge_bases.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('knowledge_base_id', 'user_id', name='uq_kb_member')
    )
    op.create_index('ix_kb_member_kb_user', 'knowledge_base_members', ['knowledge_base_id', 'user_id'], unique=False)

    # Documents table
    op.create_table('documents',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('knowledge_base_id', sa.UUID(), nullable=False),
        sa.Column('filename', sa.Text(), nullable=False),
        sa.Column('file_type', sa.Text(), nullable=False),
        sa.Column('mime_type', sa.Text(), nullable=True),
        sa.Column('file_size', sa.Integer(), nullable=True),
        sa.Column('sha256', sa.Text(), nullable=False),
        sa.Column('storage_provider', sa.Text(), nullable=True, server_default='cos'),
        sa.Column('storage_key', sa.Text(), nullable=False),
        sa.Column('status', sa.Text(), nullable=True, server_default='uploaded'),
        sa.Column('current_revision_id', sa.UUID(), nullable=True),
        sa.Column('created_by', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.ForeignKeyConstraint(['knowledge_base_id'], ['knowledge_bases.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_document_kb_status', 'documents', ['knowledge_base_id', 'status'], unique=False)
    op.create_index('ix_document_sha256_deleted', 'documents', ['sha256', 'deleted_at'], unique=False)
    op.create_index(op.f('ix_documents_sha256'), 'documents', ['sha256'], unique=False)

    # Document revisions table
    op.create_table('document_revisions',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('document_id', sa.UUID(), nullable=False),
        sa.Column('revision_number', sa.Integer(), nullable=False),
        sa.Column('parser_version', sa.Text(), nullable=True),
        sa.Column('chunker_version', sa.Text(), nullable=True),
        sa.Column('embedding_model', sa.Text(), nullable=True),
        sa.Column('embedding_dimensions', sa.Integer(), nullable=True),
        sa.Column('status', sa.Text(), nullable=True, server_default='pending'),
        sa.Column('error_code', sa.Text(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('page_count', sa.Integer(), nullable=True),
        sa.Column('chunk_count', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('document_id', 'revision_number', name='uq_doc_revision')
    )
    op.create_index('ix_revision_document', 'document_revisions', ['document_id', 'revision_number'], unique=False)

    # Document sections table
    op.create_table('document_sections',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('revision_id', sa.UUID(), nullable=False),
        sa.Column('section_index', sa.Integer(), nullable=False),
        sa.Column('section_type', sa.Text(), nullable=False),
        sa.Column('title', sa.Text(), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('page_start', sa.Integer(), nullable=True),
        sa.Column('page_end', sa.Integer(), nullable=True),
        sa.Column('section_path', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('extra_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(['revision_id'], ['document_revisions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_section_revision_index', 'document_sections', ['revision_id', 'section_index'], unique=False)

    # RAG chunks table - new structure (keeps old table as backup, creates new one)
    op.create_table('rag_chunks_new',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('revision_id', sa.UUID(), nullable=False),
        sa.Column('document_id', sa.UUID(), nullable=False),
        sa.Column('knowledge_base_id', sa.UUID(), nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=False),
        sa.Column('parent_chunk_id', sa.UUID(), nullable=True),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('context_content', sa.Text(), nullable=True),
        sa.Column('page_start', sa.Integer(), nullable=True),
        sa.Column('page_end', sa.Integer(), nullable=True),
        sa.Column('section_path', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('extra_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('embedding', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('search_text', sa.Text(), nullable=True),
        sa.Column('search_vector', postgresql.TSVECTOR(), nullable=True),
        sa.Column('token_count', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['revision_id'], ['document_revisions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['knowledge_base_id'], ['knowledge_bases.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_chunk_id'], ['rag_chunks_new.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('knowledge_base_id', 'document_id', 'chunk_index', name='uq_chunk_kb_doc_index_new')
    )
    op.create_index('ix_chunk_new_kb_id', 'rag_chunks_new', ['knowledge_base_id'], unique=False)
    op.create_index('ix_chunk_new_doc_revision', 'rag_chunks_new', ['document_id', 'revision_id'], unique=False)
    op.create_index('ix_chunk_new_search_vector', 'rag_chunks_new', ['search_vector'], unique=False, postgresql_using='gin')

    # RAG jobs table
    op.create_table('rag_jobs',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('job_type', sa.Text(), nullable=False),
        sa.Column('document_id', sa.UUID(), nullable=False),
        sa.Column('revision_id', sa.UUID(), nullable=True),
        sa.Column('status', sa.Text(), nullable=True, server_default='pending'),
        sa.Column('priority', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('attempt_count', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('max_attempts', sa.Integer(), nullable=True, server_default='3'),
        sa.Column('available_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('locked_by', sa.Text(), nullable=True),
        sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
        sa.Column('progress', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('current_stage', sa.Text(), nullable=True),
        sa.Column('error_code', sa.Text(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['revision_id'], ['document_revisions.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_job_document', 'rag_jobs', ['document_id'], unique=False)
    op.create_index('ix_job_status_available', 'rag_jobs', ['status', 'available_at'], unique=False)

    # RAG search logs table
    op.create_table('rag_search_logs',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=True),
        sa.Column('workspace_id', sa.UUID(), nullable=True),
        sa.Column('session_id', sa.UUID(), nullable=True),
        sa.Column('query', sa.Text(), nullable=False),
        sa.Column('knowledge_base_ids', postgresql.ARRAY(sa.UUID()), nullable=True),
        sa.Column('vector_results', sa.Integer(), nullable=True),
        sa.Column('text_results', sa.Integer(), nullable=True),
        sa.Column('final_results', sa.Integer(), nullable=True),
        sa.Column('retrieval_time_ms', sa.Integer(), nullable=True),
        sa.Column('is_agent_triggered', sa.Boolean(), nullable=True, server_default='false'),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_search_log_user_time', 'rag_search_logs', ['user_id', 'created_at'], unique=False)
    op.create_index('ix_search_log_workspace', 'rag_search_logs', ['workspace_id', 'created_at'], unique=False)

    # Audit events table
    op.create_table('audit_events',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=True),
        sa.Column('workspace_id', sa.UUID(), nullable=True),
        sa.Column('knowledge_base_id', sa.UUID(), nullable=True),
        sa.Column('action', sa.Text(), nullable=False),
        sa.Column('resource_type', sa.Text(), nullable=False),
        sa.Column('resource_id', sa.UUID(), nullable=True),
        sa.Column('details', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('ip_address', sa.Text(), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['knowledge_base_id'], ['knowledge_bases.id']),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_audit_event_user_time', 'audit_events', ['user_id', 'created_at'], unique=False)
    op.create_index('ix_audit_event_workspace_time', 'audit_events', ['workspace_id', 'created_at'], unique=False)

    # Chat messages table
    op.create_table('chat_messages',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('session_id', sa.UUID(), nullable=False),
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('role', sa.Text(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('citations', postgresql.ARRAY(sa.UUID()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_chat_message_session_time', 'chat_messages', ['session_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_chat_messages_session_id'), 'chat_messages', ['session_id'], unique=False)

    # Citations table
    op.create_table('citations',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('knowledge_base_id', sa.UUID(), nullable=False),
        sa.Column('document_id', sa.UUID(), nullable=False),
        sa.Column('revision_id', sa.UUID(), nullable=False),
        sa.Column('chunk_id', sa.UUID(), nullable=False),
        sa.Column('excerpt', sa.Text(), nullable=False),
        sa.Column('context', sa.Text(), nullable=True),
        sa.Column('page_start', sa.Integer(), nullable=True),
        sa.Column('page_end', sa.Integer(), nullable=True),
        sa.Column('section_path', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('scores', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['chunk_id'], ['rag_chunks_new.id']),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id']),
        sa.ForeignKeyConstraint(['knowledge_base_id'], ['knowledge_bases.id']),
        sa.ForeignKeyConstraint(['revision_id'], ['document_revisions.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_citation_chunk', 'citations', ['chunk_id'], unique=False)
    op.create_index('ix_citation_document', 'citations', ['document_id'], unique=False)


def downgrade() -> None:
    """Drop all tables"""
    op.drop_table('citations')
    op.drop_index(op.f('ix_chat_messages_session_id'), table_name='chat_messages')
    op.drop_index('ix_chat_message_session_time', table_name='chat_messages')
    op.drop_table('chat_messages')
    op.drop_index('ix_audit_event_workspace_time', table_name='audit_events')
    op.drop_index('ix_audit_event_user_time', table_name='audit_events')
    op.drop_table('audit_events')
    op.drop_index('ix_search_log_workspace', table_name='rag_search_logs')
    op.drop_index('ix_search_log_user_time', table_name='rag_search_logs')
    op.drop_table('rag_search_logs')
    op.drop_index('ix_job_status_available', table_name='rag_jobs')
    op.drop_index('ix_job_document', table_name='rag_jobs')
    op.drop_table('rag_jobs')
    op.drop_index('ix_chunk_new_search_vector', table_name='rag_chunks_new')
    op.drop_index('ix_chunk_new_doc_revision', table_name='rag_chunks_new')
    op.drop_index('ix_chunk_new_kb_id', table_name='rag_chunks_new')
    op.drop_table('rag_chunks_new')
    op.drop_index('ix_section_revision_index', table_name='document_sections')
    op.drop_table('document_sections')
    op.drop_index('ix_revision_document', table_name='document_revisions')
    op.drop_table('document_revisions')
    op.drop_index(op.f('ix_documents_sha256'), table_name='documents')
    op.drop_index('ix_document_sha256_deleted', table_name='documents')
    op.drop_index('ix_document_kb_status', table_name='documents')
    op.drop_table('documents')
    op.drop_index('ix_kb_member_kb_user', table_name='knowledge_base_members')
    op.drop_table('knowledge_base_members')
    op.drop_index('ix_kb_workspace_id', table_name='knowledge_bases')
    op.drop_table('knowledge_bases')
    op.drop_index('ix_workspace_member_workspace_user', table_name='workspace_members')
    op.drop_table('workspace_members')
    op.drop_index(op.f('ix_workspaces_slug'), table_name='workspaces')
    op.drop_table('workspaces')
    op.drop_table('refresh_tokens')
    op.drop_index(op.f('ix_users_username'), table_name='users')
    op.drop_table('users')