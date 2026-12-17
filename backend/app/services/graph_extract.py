import json
import re

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Document, DocumentChunk, GraphEdge, GraphEdgeSource, GraphNode, GraphNodeSource
from app.providers.models import model_provider
from app.providers.neo4j_store import neo4j_store


ENTITY_SUFFIXES = "平台|系统|项目|场站|风机|设备|模块|功能|人员|规程|方案|产品|算法|模型|部门|公司"


def _normalized(value: str) -> str:
    return re.sub(r"[\s\-_—]+", "", value.strip().lower())[:255]


def _entity_type(name: str) -> str:
    for suffix, kind in [("平台", "Product"), ("系统", "System"), ("项目", "Project"), ("场站", "Station"),
                         ("风机", "Device"), ("设备", "Device"), ("人员", "Person"), ("规程", "Procedure"),
                         ("方案", "Document"), ("公司", "Organization"), ("部门", "Organization")]:
        if name.endswith(suffix):
            return kind
    return "Concept"


def _json_object(content: str) -> dict:
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.I)
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("图谱模型未返回 JSON 对象")
    return json.loads(match.group(0))


def llm_extract(text: str, title: str) -> tuple[list[dict], list[dict]]:
    prompt = f"""请从企业文档中抽取知识图谱。只返回严格 JSON，不要解释。
JSON 格式：
{{"entities":[{{"name":"实体名","type":"Organization|Project|Person|Device|System|Product|Procedure|Location|Concept","description":"说明","properties":{{"属性":"值"}},"evidence":"原文短句","confidence":0.0}}],
"relationships":[{{"source":"源实体名","target":"目标实体名","type":"USES|BELONGS_TO|LOCATED_IN|REQUIRES|PRODUCES|MANAGES|DEPENDS_ON|PART_OF|RELATED_TO","description":"关系说明","properties":{{"属性":"值"}},"evidence":"原文短句","confidence":0.0}}]}}
要求：实体必须在原文出现；关系必须有明确原文依据；属性保留型号、编号、时间、地点、职责等业务信息；合并同义实体；最多 50 个实体、80 条关系。
文档标题：{title}
文档内容：
{text[:24000]}"""
    result = _json_object(model_provider.complete([
        {"role": "system", "content": "你是企业知识图谱抽取引擎，只输出合法 JSON。"},
        {"role": "user", "content": prompt},
    ], task_type="graph_extract"))
    entities = result.get("entities", [])[:50]
    relationships = result.get("relationships", [])[:80]
    return entities, relationships


def fallback_extract(text: str, title: str) -> tuple[list[dict], list[dict]]:
    names = {title.strip()}
    pattern = rf"[A-Za-z0-9\u4e00-\u9fff]{{2,20}}(?:{ENTITY_SUFFIXES})"
    for match in re.findall(pattern, text):
        cleaned = re.sub(r"^(本|该|通过|基于|支持|实现|提供|针对|面向)", "", match).strip()
        if 2 <= len(cleaned) <= 24:
            names.add(cleaned)
    entities = [{"name": name, "type": _entity_type(name), "description": f"从《{title}》中抽取的知识实体",
                 "properties": {}, "evidence": name, "confidence": 0.72} for name in sorted(names, key=len)[:40]]
    relationships = [{"source": title, "target": item["name"], "type": "MENTIONS",
                      "description": f"《{title}》提及{item['name']}", "properties": {},
                      "evidence": item["name"], "confidence": 0.65} for item in entities if item["name"] != title]
    return entities, relationships


def extract_graph(text: str, title: str) -> tuple[list[dict], list[dict]]:
    if settings.model_enabled:
        try:
            return llm_extract(text, title)
        except Exception:
            pass
    return fallback_extract(text, title)


def build_document_graph(db: Session, doc: Document, chunks: list[DocumentChunk]) -> tuple[int, int]:
    for source in db.query(GraphEdgeSource).filter(GraphEdgeSource.doc_id == doc.id).all():
        db.delete(source)
    for source in db.query(GraphNodeSource).filter(GraphNodeSource.doc_id == doc.id).all():
        db.delete(source)
    db.flush()
    full_text = "\n".join(chunk.text_content for chunk in chunks)
    if not full_text.strip() or not chunks:
        return 0, 0
    entity_data, relationship_data = extract_graph(full_text, doc.title)
    nodes: dict[str, GraphNode] = {}
    neo4j_entities: list[dict] = []
    for item in entity_data:
        name = str(item.get("name", "")).strip()[:255]
        if len(name) < 2:
            continue
        entity_type = str(item.get("type") or _entity_type(name))[:64]
        normalized = _normalized(name)
        node = db.query(GraphNode).filter(GraphNode.tenant_id == doc.tenant_id,
                                          GraphNode.normalized_name == normalized,
                                          GraphNode.entity_type == entity_type).first()
        if not node:
            node = GraphNode(tenant_id=doc.tenant_id, canonical_name=name, normalized_name=normalized,
                             entity_type=entity_type)
            db.add(node)
            db.flush()
        node.description = str(item.get("description") or node.description or "")[:4000]
        node.properties_json = item.get("properties") if isinstance(item.get("properties"), dict) else {}
        evidence_text = str(item.get("evidence") or name)
        evidence = next((chunk for chunk in chunks if evidence_text[:30] in chunk.text_content or name in chunk.text_content), chunks[0])
        confidence = min(1.0, max(0.0, float(item.get("confidence", 0.8))))
        db.add(GraphNodeSource(node_id=node.id, chunk_id=evidence.id, doc_id=doc.id,
                               mention_text=evidence_text[:500], confidence=confidence))
        node.source_count = db.query(GraphNodeSource).filter(GraphNodeSource.node_id == node.id).count() + 1
        nodes[normalized] = node
        neo4j_entities.append({"normalized_name": normalized, "name": name, "entity_type": entity_type,
                               "description": node.description, "properties": node.properties_json})
    neo4j_relationships: list[dict] = []
    edge_count = 0
    for item in relationship_data:
        source_name, target_name = _normalized(str(item.get("source", ""))), _normalized(str(item.get("target", "")))
        source, target = nodes.get(source_name), nodes.get(target_name)
        if not source or not target or source.id == target.id:
            continue
        relation_type = re.sub(r"[^A-Za-z0-9_]", "_", str(item.get("type") or "RELATED_TO").upper())[:64]
        edge = db.query(GraphEdge).filter(GraphEdge.tenant_id == doc.tenant_id,
                                          GraphEdge.src_node_id == source.id, GraphEdge.tgt_node_id == target.id,
                                          GraphEdge.relation_type == relation_type).first()
        if not edge:
            edge = GraphEdge(tenant_id=doc.tenant_id, src_node_id=source.id, tgt_node_id=target.id,
                             relation_type=relation_type)
            db.add(edge)
            db.flush()
        edge.description = str(item.get("description") or "")[:4000]
        edge.properties_json = item.get("properties") if isinstance(item.get("properties"), dict) else {}
        edge.confidence = min(1.0, max(0.0, float(item.get("confidence", 0.8))))
        evidence_text = str(item.get("evidence") or edge.description)
        evidence = next((chunk for chunk in chunks if evidence_text[:30] in chunk.text_content), chunks[0])
        db.add(GraphEdgeSource(edge_id=edge.id, chunk_id=evidence.id, doc_id=doc.id,
                               evidence_text=evidence_text[:1000], confidence=edge.confidence))
        neo4j_relationships.append({"source_name": source_name, "target_name": target_name,
                                    "relation_type": relation_type, "description": edge.description,
                                    "confidence": edge.confidence, "evidence": evidence_text[:1000],
                                    "properties": edge.properties_json})
        edge_count += 1
    db.flush()
    if neo4j_store.enabled:
        try:
            neo4j_store.replace_document_graph(doc.tenant_id, doc.id, doc.title, neo4j_entities, neo4j_relationships)
        except Exception:
            # SQL evidence remains available; Neo4j can be replayed after its service recovers.
            pass
    return len(nodes), edge_count


def remove_document_graph(db: Session, doc: Document) -> None:
    """Delete graph evidence and prune SQL entities no longer backed by documents."""
    from app.providers.neo4j_store import neo4j_store
    db.query(GraphEdgeSource).filter(GraphEdgeSource.doc_id == doc.id).delete(synchronize_session=False)
    db.query(GraphNodeSource).filter(GraphNodeSource.doc_id == doc.id).delete(synchronize_session=False)
    # Edges and nodes are shared across documents; only remove true orphans.
    orphan_edges = db.query(GraphEdge).filter(
        ~GraphEdge.id.in_(db.query(GraphEdgeSource.edge_id).distinct())
    ).all()
    for edge in orphan_edges:
        db.delete(edge)
    db.flush()
    orphan_nodes = db.query(GraphNode).filter(
        ~GraphNode.id.in_(db.query(GraphNodeSource.node_id).distinct())
    ).all()
    for node in orphan_nodes:
        db.delete(node)
    db.flush()
    for node in db.query(GraphNode).all():
        node.source_count = db.query(GraphNodeSource).filter(GraphNodeSource.node_id == node.id).count()
    if neo4j_store.enabled:
        try:
            neo4j_store.delete_document_graph(doc.tenant_id, doc.id)
        except Exception:
            pass
