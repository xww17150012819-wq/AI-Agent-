import httpx

from app.core.config import settings


class Neo4jStore:
    """Small Neo4j HTTP transactional client; avoids coupling ingestion to a driver runtime."""

    @property
    def enabled(self) -> bool:
        return settings.graph_backend == "neo4j" and bool(settings.neo4j_password)

    def _commit(self, statements: list[dict]) -> None:
        if not self.enabled or not statements:
            return
        response = httpx.post(
            f"{settings.neo4j_uri.rstrip('/')}/db/{settings.neo4j_database}/tx/commit",
            auth=(settings.neo4j_username, settings.neo4j_password),
            json={"statements": statements},
            timeout=settings.model_timeout_seconds,
        )
        response.raise_for_status()
        errors = response.json().get("errors", [])
        if errors:
            raise RuntimeError(errors[0].get("message", "Neo4j 写入失败"))

    def replace_document_graph(self, tenant_id: str, doc_id: str, title: str,
                               entities: list[dict], relationships: list[dict]) -> None:
        statements = [{
            "statement": "MATCH ()-[r]->() WHERE r.tenant_id=$tenant_id AND r.doc_id=$doc_id DELETE r",
            "parameters": {"tenant_id": tenant_id, "doc_id": doc_id},
        }, {
            "statement": "MATCH (n:KnowledgeEntity) WHERE n.tenant_id=$tenant_id AND $doc_id IN coalesce(n.doc_ids,[]) SET n.doc_ids=[x IN n.doc_ids WHERE x<>$doc_id]",
            "parameters": {"tenant_id": tenant_id, "doc_id": doc_id},
        }]
        statements.extend({
            "statement": """
                MERGE (n:KnowledgeEntity {tenant_id:$tenant_id, normalized_name:$normalized_name, entity_type:$entity_type})
                SET n.name=$name, n.description=$description, n += $properties,
                    n.doc_ids=CASE WHEN $doc_id IN coalesce(n.doc_ids,[]) THEN n.doc_ids ELSE coalesce(n.doc_ids,[])+$doc_id END,
                    n.updated_at=datetime()
            """,
            "parameters": {"tenant_id": tenant_id, "doc_id": doc_id, **entity},
        } for entity in entities)
        statements.extend({
            "statement": """
                MATCH (s:KnowledgeEntity {tenant_id:$tenant_id, normalized_name:$source_name})
                MATCH (t:KnowledgeEntity {tenant_id:$tenant_id, normalized_name:$target_name})
                MERGE (s)-[r:RELATED_TO {tenant_id:$tenant_id, doc_id:$doc_id, relation_type:$relation_type}]->(t)
                SET r.description=$description, r.confidence=$confidence, r.evidence=$evidence,
                    r.document_title=$title, r.updated_at=datetime()
                SET r += $properties
            """,
            "parameters": {"tenant_id": tenant_id, "doc_id": doc_id, "title": title, **relation},
        } for relation in relationships)
        self._commit(statements)

    def delete_document_graph(self, tenant_id: str, doc_id: str) -> None:
        """Remove the document's evidence from Neo4j and prune orphan entities."""
        self._commit([{
            "statement": "MATCH ()-[r]->() WHERE r.tenant_id=$tenant_id AND r.doc_id=$doc_id DELETE r",
            "parameters": {"tenant_id": tenant_id, "doc_id": doc_id},
        }, {
            "statement": "MATCH (n:KnowledgeEntity) WHERE n.tenant_id=$tenant_id AND $doc_id IN coalesce(n.doc_ids,[]) SET n.doc_ids=[x IN n.doc_ids WHERE x<>$doc_id]",
            "parameters": {"tenant_id": tenant_id, "doc_id": doc_id},
        }, {
            "statement": "MATCH (n:KnowledgeEntity) WHERE n.tenant_id=$tenant_id AND size(coalesce(n.doc_ids,[]))=0 DETACH DELETE n",
            "parameters": {"tenant_id": tenant_id},
        }])

    def health(self) -> bool:
        if not self.enabled:
            return False
        try:
            self._commit([{"statement": "RETURN 1 AS ok"}])
            return True
        except Exception:
            return False


neo4j_store = Neo4jStore()
