from collections import defaultdict

from app.db.session import SessionLocal
from app.models import Document, GraphEdge, GraphEdgeSource, GraphNode, GraphNodeSource
from app.providers.neo4j_store import neo4j_store


def main() -> None:
    db = SessionLocal()
    synced = 0
    try:
        for doc in db.query(Document).filter(Document.process_graph.is_(True)).all():
            node_sources = db.query(GraphNodeSource).filter(GraphNodeSource.doc_id == doc.id).all()
            edge_sources = db.query(GraphEdgeSource).filter(GraphEdgeSource.doc_id == doc.id).all()
            nodes = {source.node_id: db.get(GraphNode, source.node_id) for source in node_sources}
            entities = [{"normalized_name": node.normalized_name, "name": node.canonical_name,
                         "entity_type": node.entity_type, "description": node.description,
                         "properties": node.properties_json or {}}
                        for node in nodes.values() if node]
            relations = []
            for source in edge_sources:
                edge = db.get(GraphEdge, source.edge_id)
                if not edge or edge.src_node_id not in nodes or edge.tgt_node_id not in nodes:
                    continue
                relations.append({"source_name": nodes[edge.src_node_id].normalized_name,
                                  "target_name": nodes[edge.tgt_node_id].normalized_name,
                                  "relation_type": edge.relation_type, "description": edge.description,
                                  "confidence": edge.confidence, "evidence": source.evidence_text,
                                  "properties": edge.properties_json or {}})
            if entities:
                neo4j_store.replace_document_graph(doc.tenant_id, doc.id, doc.title, entities, relations)
                synced += 1
        print(f"synced_documents={synced}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
