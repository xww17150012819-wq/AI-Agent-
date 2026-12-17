from fastapi.testclient import TestClient

from app.main import app
import uuid


def test_health_and_login():
    with TestClient(app) as client:
        health = client.get("/health/ready")
        assert health.status_code == 200
        assert health.json()["dependencies"]["database"] is True
        response = client.post("/api/v1/auth/login", json={"username": "admin", "password": "Admin@123"})
        assert response.status_code == 200
        token = response.json()["access_token"]
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["role"] == "admin"


def test_upload_then_search():
    marker = f"风机巡检测试知识-{uuid.uuid4().hex}"
    with TestClient(app) as client:
        login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "Admin@123"})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        uploaded = client.post(
            "/api/v1/documents",
            headers=headers,
            data={"scope_type": "company", "category": "技术"},
            files={"file": ("巡检规程.txt", f"{marker}。巡检前必须检查安全工器具。", "text/plain")},
        )
        assert uploaded.status_code == 202
        result = client.post("/api/v1/knowledge/search", headers=headers,
                             json={"query": marker, "modes": ["bm25"], "top_k": 10})
        assert result.status_code == 200
        assert any(marker in item["snippet"] for item in result.json()["items"])
