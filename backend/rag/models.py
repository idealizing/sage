"""SQLAlchemy models for Sage RAG"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Column, String, Text, DateTime, Integer, ForeignKey, UniqueConstraint, Index, Boolean, JSON
from sqlalchemy.dialects.postgresql import UUID, JSONB, TSVECTOR, ARRAY
from sqlalchemy.orm import relationship, declarative_base

Base = declarative_base()


class User(Base):
    """用户表"""
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(Text, unique=True, nullable=False, index=True)
    password_hash = Column(Text, nullable=False)
    display_name = Column(Text, nullable=False)
    status = Column(Text, default="active")
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    workspace_memberships = relationship("WorkspaceMember", back_populates="user", cascade="all, delete-orphan")
    knowledge_base_memberships = relationship("KnowledgeBaseMember", back_populates="user", cascade="all, delete-orphan")
    audit_events = relationship("AuditEvent", back_populates="user")


class RefreshToken(Base):
    """刷新令牌表"""
    __tablename__ = "refresh_tokens"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash = Column(Text, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="refresh_tokens")


class Workspace(Base):
    """工作空间表"""
    __tablename__ = "workspaces"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(Text, nullable=False)
    slug = Column(Text, unique=True, nullable=False, index=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    members = relationship("WorkspaceMember", back_populates="workspace", cascade="all, delete-orphan")
    knowledge_bases = relationship("KnowledgeBase", back_populates="workspace", cascade="all, delete-orphan")


class WorkspaceMember(Base):
    """工作空间成员表"""
    __tablename__ = "workspace_members"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = Column(Text, nullable=False, default="member")  # owner/admin/member
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    # Relationships
    workspace = relationship("Workspace", back_populates="members")
    user = relationship("User", back_populates="workspace_memberships")

    # Constraints
    __table_args__ = (
        UniqueConstraint('workspace_id', 'user_id', name='uq_workspace_member'),
        Index('ix_workspace_member_workspace_user', 'workspace_id', 'user_id'),
    )


class KnowledgeBase(Base):
    """知识库表"""
    __tablename__ = "knowledge_bases"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    name = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    status = Column(Text, default="active")  # active/archived
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    workspace = relationship("Workspace", back_populates="knowledge_bases")
    members = relationship("KnowledgeBaseMember", back_populates="knowledge_base", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="knowledge_base", cascade="all, delete-orphan")

    # Constraints
    __table_args__ = (
        UniqueConstraint('workspace_id', 'name', name='uq_kb_workspace_name'),
        Index('ix_kb_workspace_id', 'workspace_id'),
    )


class KnowledgeBaseMember(Base):
    """知识库成员表"""
    __tablename__ = "knowledge_base_members"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    knowledge_base_id = Column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = Column(Text, nullable=False, default="viewer")  # owner/editor/viewer
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    # Relationships
    knowledge_base = relationship("KnowledgeBase", back_populates="members")
    user = relationship("User", back_populates="knowledge_base_memberships")

    # Constraints
    __table_args__ = (
        UniqueConstraint('knowledge_base_id', 'user_id', name='uq_kb_member'),
        Index('ix_kb_member_kb_user', 'knowledge_base_id', 'user_id'),
    )


class Document(Base):
    """文档表"""
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    knowledge_base_id = Column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    filename = Column(Text, nullable=False)
    file_type = Column(Text, nullable=False)
    mime_type = Column(Text, nullable=True)
    file_size = Column(Integer, nullable=True)
    sha256 = Column(Text, nullable=False, index=True)
    storage_provider = Column(Text, default="cos")
    storage_key = Column(Text, nullable=False)
    status = Column(Text, default="uploaded")  # uploaded/queued/parsing/chunking/embedding/ready/failed/ocr_required/deleting/deleted
    current_revision_id = Column(UUID(as_uuid=True), nullable=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    knowledge_base = relationship("KnowledgeBase", back_populates="documents")
    revisions = relationship("DocumentRevision", back_populates="document", cascade="all, delete-orphan")

    # Constraints
    __table_args__ = (
        Index('ix_document_kb_status', 'knowledge_base_id', 'status'),
        Index('ix_document_sha256_deleted', 'sha256', 'deleted_at'),
    )


class DocumentRevision(Base):
    """文档版本表"""
    __tablename__ = "document_revisions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    revision_number = Column(Integer, nullable=False)
    parser_version = Column(Text, nullable=True)
    chunker_version = Column(Text, nullable=True)
    embedding_model = Column(Text, nullable=True)
    embedding_dimensions = Column(Integer, nullable=True)
    status = Column(Text, default="pending")  # pending/processing/ready/failed
    error_code = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    page_count = Column(Integer, nullable=True)
    chunk_count = Column(Integer, nullable=True, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    document = relationship("Document", back_populates="revisions")
    sections = relationship("DocumentSection", back_populates="revision", cascade="all, delete-orphan")
    chunks = relationship("RagChunk", back_populates="revision", cascade="all, delete-orphan")

    # Constraints
    __table_args__ = (
        UniqueConstraint('document_id', 'revision_number', name='uq_doc_revision'),
        Index('ix_revision_document', 'document_id', 'revision_number'),
    )


class DocumentSection(Base):
    """文档结构表"""
    __tablename__ = "document_sections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id = Column(UUID(as_uuid=True), ForeignKey("document_revisions.id", ondelete="CASCADE"), nullable=False)
    section_index = Column(Integer, nullable=False)
    section_type = Column(Text, nullable=False)  # heading/paragraph/table/list/code/page
    title = Column(Text, nullable=True)
    content = Column(Text, nullable=False)
    page_start = Column(Integer, nullable=True)
    page_end = Column(Integer, nullable=True)
    section_path = Column(JSONB, nullable=True)
    extra_metadata = Column(JSONB, nullable=True)

    # Relationships
    revision = relationship("DocumentRevision", back_populates="sections")

    # Constraints
    __table_args__ = (
        Index('ix_section_revision_index', 'revision_id', 'section_index'),
    )


class RagChunk(Base):
    """RAG 文本块表"""
    __tablename__ = "rag_chunks"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    revision_id = Column(UUID(as_uuid=True), ForeignKey("document_revisions.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    knowledge_base_id = Column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    parent_chunk_id = Column(UUID(as_uuid=True), ForeignKey("rag_chunks.id", ondelete="SET NULL"), nullable=True)
    content = Column(Text, nullable=False)
    context_content = Column(Text, nullable=True)
    page_start = Column(Integer, nullable=True)
    page_end = Column(Integer, nullable=True)
    section_path = Column(JSONB, nullable=True)
    extra_metadata = Column(JSONB, nullable=True)
    embedding = Column("embedding", JSONB, nullable=True)  # 存储为 JSON 数组，数据库使用 pgvector
    search_text = Column(Text, nullable=True)  # 中文分词后的文本
    search_vector = Column(TSVECTOR, nullable=True)  # PostgreSQL 全文检索向量
    token_count = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    # Relationships
    revision = relationship("DocumentRevision", back_populates="chunks")
    parent_chunk = relationship("RagChunk", remote_side=[id], foreign_keys=[parent_chunk_id])
    child_chunks = relationship("RagChunk", back_populates="parent_chunk", foreign_keys=[parent_chunk_id])

    # Constraints
    __table_args__ = (
        UniqueConstraint('knowledge_base_id', 'document_id', 'chunk_index', name='uq_chunk_kb_doc_index'),
        Index('ix_chunk_kb_id', 'knowledge_base_id'),
        Index('ix_chunk_doc_revision', 'document_id', 'revision_id'),
        Index('ix_chunk_embedding', 'embedding', postgresql_using='vector_cosine_ops'),
        Index('ix_chunk_search_vector', 'search_vector', postgresql_using='gin'),
    )


class RagJob(Base):
    """RAG 任务表"""
    __tablename__ = "rag_jobs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_type = Column(Text, nullable=False)  # ingest/reindex/delete
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    revision_id = Column(UUID(as_uuid=True), ForeignKey("document_revisions.id", ondelete="SET NULL"), nullable=True)
    status = Column(Text, default="pending")  # pending/running/succeeded/failed/dead
    priority = Column(Integer, default=0)
    attempt_count = Column(Integer, default=0)
    max_attempts = Column(Integer, default=3)
    available_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    locked_by = Column(Text, nullable=True)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    progress = Column(Integer, default=0)
    current_stage = Column(Text, nullable=True)
    error_code = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    # Constraints
    __table_args__ = (
        Index('ix_job_status_available', 'status', 'available_at'),
        Index('ix_job_document', 'document_id'),
    )


class RagSearchLog(Base):
    """检索日志表"""
    __tablename__ = "rag_search_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=True)
    session_id = Column(UUID(as_uuid=True), nullable=True)
    query = Column(Text, nullable=False)
    knowledge_base_ids = Column(ARRAY(UUID(as_uuid=True)), nullable=True)
    vector_results = Column(Integer, nullable=True)
    text_results = Column(Integer, nullable=True)
    final_results = Column(Integer, nullable=True)
    retrieval_time_ms = Column(Integer, nullable=True)
    is_agent_triggered = Column(Boolean, default=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    # Constraints
    __table_args__ = (
        Index('ix_search_log_user_time', 'user_id', 'created_at'),
        Index('ix_search_log_workspace', 'workspace_id', 'created_at'),
    )


class AuditEvent(Base):
    """审计日志表"""
    __tablename__ = "audit_events"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=True)
    knowledge_base_id = Column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id"), nullable=True)
    action = Column(Text, nullable=False)  # create/update/delete/invite/leave etc.
    resource_type = Column(Text, nullable=False)  # workspace/knowledge_base/document/user etc.
    resource_id = Column(UUID(as_uuid=True), nullable=True)
    details = Column(JSONB, nullable=True)
    ip_address = Column(Text, nullable=True)
    user_agent = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="audit_events")

    # Constraints
    __table_args__ = (
        Index('ix_audit_event_user_time', 'user_id', 'created_at'),
        Index('ix_audit_event_workspace_time', 'workspace_id', 'created_at'),
    )


class ChatMessage(Base):
    """聊天消息表（含引用）"""
    __tablename__ = "chat_messages"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    workspace_id = Column(UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    role = Column(Text, nullable=False)  # user/assistant
    content = Column(Text, nullable=False)
    citations = Column(ARRAY(UUID(as_uuid=True)), nullable=True)  # 关联的 citation ID 列表
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    # Constraints
    __table_args__ = (
        Index('ix_chat_message_session_time', 'session_id', 'created_at'),
    )


class Citation(Base):
    """引用记录表"""
    __tablename__ = "citations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    knowledge_base_id = Column(UUID(as_uuid=True), ForeignKey("knowledge_bases.id"), nullable=False)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id"), nullable=False)
    revision_id = Column(UUID(as_uuid=True), ForeignKey("document_revisions.id"), nullable=False)
    chunk_id = Column(UUID(as_uuid=True), ForeignKey("rag_chunks.id"), nullable=False)
    excerpt = Column(Text, nullable=False)
    context = Column(Text, nullable=True)
    page_start = Column(Integer, nullable=True)
    page_end = Column(Integer, nullable=True)
    section_path = Column(JSONB, nullable=True)
    scores = Column(JSONB, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)

    # Constraints
    __table_args__ = (
        Index('ix_citation_chunk', 'chunk_id'),
        Index('ix_citation_document', 'document_id'),
    )