import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def new_id() -> str:
    return uuid.uuid4().hex


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class DocumentStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    QUEUED = "QUEUED"
    PARSING = "PARSING"
    CHUNKING = "CHUNKING"
    INDEXING = "INDEXING"
    READY = "READY"
    FAILED = "FAILED"
    DELETING = "DELETING"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "user"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(64))
    department: Mapped[str] = mapped_column(String(128), default="")
    role: Mapped[str] = mapped_column(String(32), default="member")
    status: Mapped[str] = mapped_column(String(16), default="enabled")


class UserPermission(Base, TimestampMixin):
    """Per-user data scope. A separate table keeps existing user accounts compatible."""
    __tablename__ = "user_permission"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_user_permission"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("user.id"), index=True)
    access_level: Mapped[str] = mapped_column(String(24), default="project")
    category_scope: Mapped[str] = mapped_column(String(16), default="own")
    project_ids: Mapped[list] = mapped_column(JSON, default=list)
    modules: Mapped[list] = mapped_column(JSON, default=list)


class Role(Base, TimestampMixin):
    __tablename__ = "role"
    __table_args__ = (UniqueConstraint("tenant_id", "key", name="uq_role_key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    key: Mapped[str] = mapped_column(String(48), index=True)
    name: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(String(255), default="")
    scope: Mapped[str] = mapped_column(String(24), default="company")
    modules: Mapped[list] = mapped_column(JSON, default=list)


class Organization(Base, TimestampMixin):
    __tablename__ = "organization"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_organization_code"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    code: Mapped[str] = mapped_column(String(64), index=True)
    parent_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="active")


class Project(Base, TimestampMixin):
    __tablename__ = "project"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_project_code"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    code: Mapped[str] = mapped_column(String(64), index=True)
    org_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="active")


class Document(Base, TimestampMixin):
    __tablename__ = "doc_registry"
    __table_args__ = (UniqueConstraint("tenant_id", "dedupe_key", name="uq_doc_dedupe"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    title: Mapped[str] = mapped_column(String(255))
    file_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(128), default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    dedupe_key: Mapped[str] = mapped_column(String(255))
    object_uri: Mapped[str] = mapped_column(String(512))
    scope_type: Mapped[str] = mapped_column(String(16), default="company", index=True)
    org_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    project_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    access_level: Mapped[str] = mapped_column(String(24), default="internal", index=True)
    process_chunking: Mapped[bool] = mapped_column(Boolean, default=True)
    process_graph: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[str] = mapped_column(String(64), default="未分类", index=True)
    status: Mapped[str] = mapped_column(String(24), default=DocumentStatus.UPLOADED.value, index=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    created_by: Mapped[str] = mapped_column(ForeignKey("user.id"))


class DocumentChunk(Base, TimestampMixin):
    __tablename__ = "document_chunk"
    __table_args__ = (UniqueConstraint("doc_id", "version_no", "chunk_no", name="uq_doc_chunk"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("doc_registry.id", ondelete="CASCADE"), index=True)
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    chunk_no: Mapped[int] = mapped_column(Integer)
    text_content: Mapped[str] = mapped_column(Text)
    text_hash: Mapped[str] = mapped_column(String(64))
    page_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    token_count: Mapped[int] = mapped_column(Integer, default=0)
    index_status: Mapped[str] = mapped_column(String(16), default="READY")
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    embedding_vector: Mapped[list | None] = mapped_column(JSON, nullable=True)


class IngestJob(Base, TimestampMixin):
    __tablename__ = "ingest_job"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("doc_registry.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="QUEUED", index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    current_stage: Mapped[str] = mapped_column(String(32), default="QUEUED")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class GraphNode(Base, TimestampMixin):
    __tablename__ = "graph_node"
    __table_args__ = (UniqueConstraint("tenant_id", "workspace", "normalized_name", "entity_type", name="uq_graph_node"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    workspace: Mapped[str] = mapped_column(String(64), default="default", index=True)
    canonical_name: Mapped[str] = mapped_column(String(255), index=True)
    normalized_name: Mapped[str] = mapped_column(String(255), index=True)
    entity_type: Mapped[str] = mapped_column(String(64), default="Other", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    properties_json: Mapped[dict] = mapped_column(JSON, default=dict)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    source_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="active")


class GraphEdge(Base, TimestampMixin):
    __tablename__ = "graph_edge"
    __table_args__ = (UniqueConstraint("tenant_id", "workspace", "src_node_id", "tgt_node_id", "relation_type", name="uq_graph_edge"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    workspace: Mapped[str] = mapped_column(String(64), default="default", index=True)
    src_node_id: Mapped[str] = mapped_column(ForeignKey("graph_node.id", ondelete="CASCADE"), index=True)
    tgt_node_id: Mapped[str] = mapped_column(ForeignKey("graph_node.id", ondelete="CASCADE"), index=True)
    relation_type: Mapped[str] = mapped_column(String(64), default="RELATED_TO", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    properties_json: Mapped[dict] = mapped_column(JSON, default=dict)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    manually_edited: Mapped[bool] = mapped_column(Boolean, default=False)


class GraphNodeSource(Base, TimestampMixin):
    __tablename__ = "graph_node_source"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    node_id: Mapped[str] = mapped_column(ForeignKey("graph_node.id", ondelete="CASCADE"), index=True)
    chunk_id: Mapped[str] = mapped_column(ForeignKey("document_chunk.id", ondelete="CASCADE"), index=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("doc_registry.id", ondelete="CASCADE"), index=True)
    mention_text: Mapped[str] = mapped_column(String(500), default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.8)


class GraphEdgeSource(Base, TimestampMixin):
    __tablename__ = "graph_edge_source"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    edge_id: Mapped[str] = mapped_column(ForeignKey("graph_edge.id", ondelete="CASCADE"), index=True)
    chunk_id: Mapped[str] = mapped_column(ForeignKey("document_chunk.id", ondelete="CASCADE"), index=True)
    doc_id: Mapped[str] = mapped_column(ForeignKey("doc_registry.id", ondelete="CASCADE"), index=True)
    evidence_text: Mapped[str] = mapped_column(String(1000), default="")
    confidence: Mapped[float] = mapped_column(Float, default=0.8)


class AppEntry(Base, TimestampMixin):
    __tablename__ = "app_entry"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(64), default="其他")
    url: Mapped[str] = mapped_column(String(512))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class BehaviorEvent(Base):
    """Append-only audit/telemetry event; raw questions stay server-side."""
    __tablename__ = "behavior_event"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    user_id: Mapped[str | None] = mapped_column(String(32), ForeignKey("user.id"), nullable=True, index=True)
    username: Mapped[str] = mapped_column(String(64), default="")
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)
    query_text: Mapped[str] = mapped_column(Text, default="")
    doc_id: Mapped[str] = mapped_column(String(32), default="", index=True)
    chunk_id: Mapped[str] = mapped_column(String(32), default="", index=True)
    project_id: Mapped[str] = mapped_column(String(32), default="", index=True)
    category: Mapped[str] = mapped_column(String(64), default="")
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    success: Mapped[bool] = mapped_column(Boolean, default=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)


class Conversation(Base, TimestampMixin):
    """A user-scoped multi-turn QA conversation."""
    __tablename__ = "conversation"
    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(32), default="default", index=True)
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("user.id"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="新对话")


class ConversationMessage(Base):
    __tablename__ = "conversation_message"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(String(64), ForeignKey("conversation.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(String(32), ForeignKey("user.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text, default="")
    sources_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, index=True)
