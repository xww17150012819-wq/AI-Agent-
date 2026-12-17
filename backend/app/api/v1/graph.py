from collections import deque

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import admin_user, current_user, document_allowed, document_scope_query
from app.db.session import get_db
from app.models import Document, DocumentChunk, GraphEdge, GraphEdgeSource, GraphNode, GraphNodeSource, User


router = APIRouter(prefix="/graph", tags=["知识图谱"])


class NodePatch(BaseModel):
    canonical_name: str | None = None
    entity_type: str | None = None
    description: str | None = None
    properties: dict | None = None


class EdgePatch(BaseModel):
    relation_type: str | None = None
    description: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)


class MergeBody(BaseModel):
    source_node_ids: list[str] = Field(min_length=1)
    target_node_id: str


@router.get("/subgraph")
def subgraph(query: str = "", depth: int = 2, max_nodes: int = 100, scope: str = "all",
             org_id: str | None = None, project_id: str | None = None, db: Session = Depends(get_db),
             user: User = Depends(current_user)):
    depth, max_nodes = min(max(depth, 0), 3), min(max(max_nodes, 1), 200)
    if scope not in {"all", "company", "project"}:
        raise HTTPException(422, "图谱范围无效")
    allowed_nodes = _scoped_node_ids(db, user, scope, org_id, project_id)
    allowed_edges = _scoped_edge_ids(db, user, scope, org_id, project_id)
    roots_q = db.query(GraphNode).filter(GraphNode.tenant_id == user.tenant_id, GraphNode.status == "active")
    if allowed_nodes is not None:
        roots_q = roots_q.filter(GraphNode.id.in_(allowed_nodes))
    if query:
        roots_q = roots_q.filter(or_(GraphNode.canonical_name.contains(query), GraphNode.description.contains(query)))
    # Start from a small set of important seeds and let BFS spend the remaining
    # budget on their neighbours. Loading ``max_nodes`` roots here used to fill
    # the budget before traversal started, producing a page full of isolated
    # dots even when relationships existed.
    seed_limit = 10 if query else min(16, max_nodes)
    if scope == "all" and not query:
        # 总体图谱需要同时体现公司级与项目级知识。若直接按全局权重取种子，
        # 节点较多的一侧会占满预算，导致另一侧在画布上完全不可见。
        company_node_ids = _scoped_node_ids(db, user, "company", None, None)
        project_node_ids = _scoped_node_ids(db, user, "project", None, None)
        company_limit = (seed_limit + 1) // 2
        project_limit = seed_limit - company_limit
        company_roots = (roots_q.filter(GraphNode.id.in_(company_node_ids))
                         .order_by(GraphNode.source_count.desc(), GraphNode.weight.desc())
                         .limit(company_limit).all())
        project_roots = (roots_q.filter(GraphNode.id.in_(project_node_ids))
                         .order_by(GraphNode.source_count.desc(), GraphNode.weight.desc())
                         .limit(project_limit).all())
        roots_by_id = {node.id: node for node in company_roots}
        roots_by_id.update({node.id: node for node in project_roots})
        roots = list(roots_by_id.values())
    else:
        roots = roots_q.order_by(GraphNode.source_count.desc(), GraphNode.weight.desc()).limit(seed_limit).all()
    visited, selected_edges = {node.id: node for node in roots}, {}
    frontier = deque((node.id, 0) for node in roots)
    while frontier and len(visited) < max_nodes:
        node_id, level = frontier.popleft()
        if level >= depth:
            continue
        edge_q = db.query(GraphEdge).filter(GraphEdge.tenant_id == user.tenant_id,
                                             or_(GraphEdge.src_node_id == node_id, GraphEdge.tgt_node_id == node_id))
        if allowed_edges is not None:
            edge_q = edge_q.filter(GraphEdge.id.in_(allowed_edges))
        edges = edge_q.limit(200).all()
        for edge in edges:
            selected_edges[edge.id] = edge
            other_id = edge.tgt_node_id if edge.src_node_id == node_id else edge.src_node_id
            if other_id not in visited and len(visited) < max_nodes:
                other = db.get(GraphNode, other_id)
                if other:
                    visited[other.id] = other
                    frontier.append((other.id, level + 1))
    visible_edges = [edge for edge in selected_edges.values()
                     if edge.src_node_id in visited and edge.tgt_node_id in visited]
    return {"nodes": [node_json(n) for n in visited.values()], "edges": [edge_json(e) for e in visible_edges],
            "truncated": len(visited) >= max_nodes}


@router.get("/stats")
def stats(scope: str = "all", org_id: str | None = None, project_id: str | None = None,
          db: Session = Depends(get_db), user: User = Depends(current_user)):
    node_q = db.query(GraphNode).filter(GraphNode.tenant_id == user.tenant_id)
    edge_q = db.query(GraphEdge).filter(GraphEdge.tenant_id == user.tenant_id)
    allowed_nodes = _scoped_node_ids(db, user, scope, org_id, project_id)
    allowed_edges = _scoped_edge_ids(db, user, scope, org_id, project_id)
    if allowed_nodes is not None:
        node_q = node_q.filter(GraphNode.id.in_(allowed_nodes))
    if allowed_edges is not None:
        edge_q = edge_q.filter(GraphEdge.id.in_(allowed_edges))
    nodes, edges = node_q.count(), edge_q.count()
    return {"nodes": nodes, "edges": edges}


@router.get("/nodes/{node_id}/sources")
def node_sources(node_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    node = db.get(GraphNode, node_id)
    if not node or node.tenant_id != user.tenant_id:
        raise HTTPException(404, "节点不存在")
    sources = db.query(GraphNodeSource).filter(GraphNodeSource.node_id == node_id).all()
    return [_source_json(source, source.mention_text, db, user) for source in sources
            if _source_allowed(source.doc_id, db, user)]


@router.get("/edges/{edge_id}/sources")
def edge_sources(edge_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    edge = db.get(GraphEdge, edge_id)
    if not edge or edge.tenant_id != user.tenant_id:
        raise HTTPException(404, "关系不存在")
    sources = db.query(GraphEdgeSource).filter(GraphEdgeSource.edge_id == edge_id).all()
    return [_source_json(source, source.evidence_text, db, user) for source in sources
            if _source_allowed(source.doc_id, db, user)]


@router.patch("/nodes/{node_id}")
def edit_node(node_id: str, body: NodePatch, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    node = db.get(GraphNode, node_id)
    if not node or node.tenant_id != user.tenant_id:
        raise HTTPException(404, "节点不存在")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(node, "properties_json" if key == "properties" else key, value)
    if body.canonical_name:
        node.normalized_name = body.canonical_name.strip().lower()
    db.commit()
    return node_json(node)


@router.patch("/edges/{edge_id}")
def edit_edge(edge_id: str, body: EdgePatch, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    edge = db.get(GraphEdge, edge_id)
    if not edge or edge.tenant_id != user.tenant_id:
        raise HTTPException(404, "关系不存在")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(edge, key, value)
    edge.manually_edited = True
    db.commit()
    return edge_json(edge)


@router.post("/nodes/merge")
def merge_nodes(body: MergeBody, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    target = db.get(GraphNode, body.target_node_id)
    if not target or target.tenant_id != user.tenant_id:
        raise HTTPException(404, "目标节点不存在")
    for source_id in set(body.source_node_ids) - {target.id}:
        source = db.get(GraphNode, source_id)
        if not source or source.tenant_id != user.tenant_id:
            continue
        for edge in db.query(GraphEdge).filter(or_(GraphEdge.src_node_id == source.id, GraphEdge.tgt_node_id == source.id)).all():
            if edge.src_node_id == source.id:
                edge.src_node_id = target.id
            if edge.tgt_node_id == source.id:
                edge.tgt_node_id = target.id
        source.status = "merged"
    db.commit()
    return node_json(target)


def node_json(node: GraphNode) -> dict:
    return {"id": node.id, "name": node.canonical_name, "type": node.entity_type,
            "description": node.description, "properties": node.properties_json, "source_count": node.source_count}


def edge_json(edge: GraphEdge) -> dict:
    return {"id": edge.id, "source": edge.src_node_id, "target": edge.tgt_node_id,
            "type": edge.relation_type, "description": edge.description,
            "properties": edge.properties_json, "confidence": edge.confidence}


def _source_allowed(doc_id: str, db: Session, user: User) -> bool:
    doc = db.get(Document, doc_id)
    return document_allowed(db, user, doc)


def _source_json(source, evidence: str, db: Session, user: User) -> dict:
    doc = db.get(Document, source.doc_id)
    chunk = db.get(DocumentChunk, source.chunk_id)
    return {"id": source.id, "doc_id": source.doc_id, "chunk_id": source.chunk_id,
            "title": doc.title if doc else "未知文档", "file_name": doc.file_name if doc else "",
            "mime_type": doc.mime_type if doc else "", "evidence": evidence,
            "page_from": chunk.page_from if chunk else None, "page_to": chunk.page_to if chunk else None,
            "confidence": source.confidence}


def _scoped_documents(db: Session, user: User, scope: str, org_id: str | None, project_id: str | None):
    query = document_scope_query(db, user)
    if scope == "all":
        # 总体图谱是当前用户权限范围内公司级与项目级知识的并集。
        query = query.filter(Document.scope_type.in_(("company", "project")))
    elif scope == "company":
        query = query.filter(Document.scope_type == "company")
        if org_id:
            query = query.filter(Document.org_id == org_id)
    elif scope == "project":
        query = query.filter(Document.scope_type == "project")
        if project_id:
            query = query.filter(Document.project_id == project_id)
    return query.with_entities(Document.id)


def _scoped_node_ids(db: Session, user: User, scope: str, org_id: str | None, project_id: str | None):
    docs = _scoped_documents(db, user, scope, org_id, project_id)
    return db.query(GraphNodeSource.node_id).filter(GraphNodeSource.doc_id.in_(docs)).distinct()


def _scoped_edge_ids(db: Session, user: User, scope: str, org_id: str | None, project_id: str | None):
    docs = _scoped_documents(db, user, scope, org_id, project_id)
    return db.query(GraphEdgeSource.edge_id).filter(GraphEdgeSource.doc_id.in_(docs)).distinct()
