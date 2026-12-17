from typing import Any

import httpx

from app.core.config import settings


class ElasticsearchStore:
    def _url(self, suffix: str = "") -> str:
        return f"{settings.elasticsearch_url.rstrip('/')}/{settings.elasticsearch_index}{suffix}"

    def index_chunk(self, chunk_id: str, payload: dict[str, Any]) -> None:
        response = httpx.put(self._url(f"/_doc/{chunk_id}"), json=payload, timeout=30)
        response.raise_for_status()

    def delete_document(self, tenant_id: str, doc_id: str) -> None:
        response = httpx.post(self._url("/_delete_by_query"), json={"query": {"bool": {"filter": [
            {"term": {"tenant_id": tenant_id}}, {"term": {"doc_id": doc_id}}
        ]}}}, timeout=30)
        response.raise_for_status()

    def search(self, query: str, tenant_id: str, top_k: int, vector: list[float] | None = None,
               categories: list[str] | None = None, project_ids: list[str] | None = None) -> list[dict]:
        filters: list[dict] = [{"term": {"tenant_id": tenant_id}}]
        if categories:
            filters.append({"terms": {"category": categories}})
        if project_ids:
            filters.append({"bool": {"should": [{"term": {"scope_type": "company"}},
                                                   {"terms": {"project_id": project_ids}}], "minimum_should_match": 1}})
        body: dict[str, Any] = {
            "size": top_k,
            "query": {"bool": {"must": [{"multi_match": {"query": query, "fields": ["title^2", "content", "section_path^1.3"]}}], "filter": filters}},
            "highlight": {"fields": {"content": {"fragment_size": 300, "number_of_fragments": 1}}},
        }
        if vector:
            body["knn"] = {"field": "content_vector", "query_vector": vector, "k": top_k, "num_candidates": min(400, top_k * 20), "filter": {"bool": {"filter": filters}}}
        response = httpx.post(self._url("/_search"), json=body, timeout=30)
        response.raise_for_status()
        return response.json().get("hits", {}).get("hits", [])


elasticsearch_store = ElasticsearchStore()

