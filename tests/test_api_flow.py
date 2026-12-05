from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sft_video_flow.app import create_app


@pytest.fixture()
def client(tmp_path):
    app = create_app({"data_dir": tmp_path, "demo": False})
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_import_and_list_candidate(client):
    response = client.post("/api/candidates", json={
        "url": "https://www.youtube.com/watch?v=A7kBN0rs1SI&t=10s",
        "title": "River test",
        "category": "Природа",
    })
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["canonical_url"] == "https://www.youtube.com/watch?v=A7kBN0rs1SI"
    assert item["stage"] == "new"

    listing = client.get("/api/candidates?stage=new").json()["items"]
    assert len(listing) == 1
    assert listing[0]["title"] == "River test"


def test_duplicate_import_is_rejected(client):
    payload = {"url": "https://youtu.be/A7kBN0rs1SI", "title": "River"}
    assert client.post("/api/candidates", json=payload).status_code == 201
    second = client.post("/api/candidates", json=payload)
    assert second.status_code == 409


def test_anti_requires_new_duplicate_status(client):
    item = client.post("/api/candidates", json={"url": "https://youtu.be/A7kBN0rs1SI"}).json()
    assert client.post(f"/api/candidates/{item['id']}/move", json={"stage": "anti"}).status_code == 200

    blocked = client.post(f"/api/candidates/{item['id']}/move", json={"stage": "verify"})
    assert blocked.status_code == 422
    assert "анти-дубля" in blocked.json()["detail"]

    marked = client.post(f"/api/candidates/{item['id']}/duplicate", json={"status": "new"})
    assert marked.status_code == 200
    moved = client.post(f"/api/candidates/{item['id']}/move", json={"stage": "verify"})
    assert moved.status_code == 200
    assert moved.json()["stage"] == "verify"


def test_duplicate_status_rejects_candidate(client):
    item = client.post("/api/candidates", json={"url": "https://youtu.be/A7kBN0rs1SI"}).json()
    client.post(f"/api/candidates/{item['id']}/move", json={"stage": "anti"})
    result = client.post(f"/api/candidates/{item['id']}/duplicate", json={"status": "duplicate"})
    assert result.status_code == 200
    assert result.json()["stage"] == "rejected"


def test_settings_roundtrip(client):
    response = client.put("/api/settings", json={
        "display_name": "Тест",
        "per_channel_limit": 7,
        "theme": "dark",
    })
    assert response.status_code == 200
    assert response.json()["display_name"] == "Тест"
    assert response.json()["per_channel_limit"] == "7"
    assert response.json()["theme"] == "dark"


def test_stats_counts(client):
    client.post("/api/candidates", json={"url": "https://youtu.be/A7kBN0rs1SI"})
    client.post("/api/candidates", json={"url": "https://youtu.be/CQZAh1zk2fM"})
    stats = client.get("/api/stats").json()
    assert stats["total"] == 2
    assert stats["counts"]["new"] == 2