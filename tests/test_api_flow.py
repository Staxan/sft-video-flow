from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sft_video_flow.app import create_app


@pytest.fixture()
def client(tmp_path):
    app = create_app({"data_dir": tmp_path, "demo": False, "enrich_metadata": False})
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"] == "0.7.1"


def test_classify_youtube_import(client):
    result = client.post("/api/import/classify", json={"url": "https://youtu.be/A7kBN0rs1SI"})
    assert result.status_code == 200
    assert result.json() == {"kind": "platform", "provider": "youtube"}


def test_local_video_upload_and_media_readback(client):
    uploaded = client.post(
        "/api/import/upload?filename=sample.mp4",
        content=b"sample-video-bytes",
        headers={"content-type": "application/octet-stream"},
    )
    assert uploaded.status_code == 201, uploaded.text
    candidate = uploaded.json()
    assert candidate["source_type"] == "local_upload"
    assert candidate["download_status"] == "downloaded"
    response = client.get(f"/api/candidates/{candidate['id']}/media")
    assert response.status_code == 200
    assert response.content == b"sample-video-bytes"


def test_review_requires_candidate(client):
    response = client.post("/api/candidates/missing/review")
    assert response.status_code == 404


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


def test_new_can_move_to_done_and_back(client):
    item = client.post("/api/candidates", json={"url": "https://youtu.be/A7kBN0rs1SI"}).json()
    moved = client.post(f"/api/candidates/{item['id']}/move", json={"stage": "done"})
    assert moved.status_code == 200
    assert moved.json()["stage"] == "done"
    back = client.post(f"/api/candidates/{item['id']}/move", json={"stage": "new"})
    assert back.status_code == 200
    assert back.json()["stage"] == "new"


def test_new_can_be_rejected_directly(client):
    item = client.post("/api/candidates", json={"url": "https://youtu.be/A7kBN0rs1SI"}).json()
    rejected = client.post(f"/api/candidates/{item['id']}/move", json={"stage": "rejected"})
    assert rejected.status_code == 200
    assert rejected.json()["stage"] == "rejected"


def test_bulk_import_splits_and_skips_duplicates(client):
    client.post("/api/candidates", json={"url": "https://youtu.be/A7kBN0rs1SI"})
    raw = "https://youtu.be/A7kBN0rs1SI\nhttps://www.youtube.com/watch?v=CQZAh1zk2fM\nhttps://example.com/no-video\n"
    result = client.post("/api/candidates/bulk", json={"urls": raw})
    assert result.status_code == 201
    payload = result.json()
    assert len(payload["created"]) == 2
    assert payload["duplicates"] == ["https://youtu.be/A7kBN0rs1SI"]
    assert payload["invalid"] == []


def test_duplicate_status_rejects_candidate(client):
    item = client.post("/api/candidates", json={"url": "https://youtu.be/A7kBN0rs1SI"}).json()
    result = client.post(f"/api/candidates/{item['id']}/duplicate", json={"status": "duplicate"})
    assert result.status_code == 200
    assert result.json()["stage"] == "rejected"


def test_settings_roundtrip(client):
    response = client.put("/api/settings", json={
        "display_name": "Тест",
        "per_channel_limit": 7,
        "theme": "dark",
        "max_review_minutes": 120,
        "artifact_sensitivity": "high",
        "cache_retention_days": 90,
    })
    assert response.status_code == 200
    assert response.json()["display_name"] == "Тест"
    assert response.json()["per_channel_limit"] == "7"
    assert response.json()["theme"] == "dark"
    assert response.json()["max_review_minutes"] == "120"
    assert response.json()["artifact_sensitivity"] == "high"
    assert response.json()["cache_retention_days"] == "90"


def test_stats_counts(client):
    client.post("/api/candidates", json={"url": "https://youtu.be/A7kBN0rs1SI"})
    client.post("/api/candidates", json={"url": "https://youtu.be/CQZAh1zk2fM"})
    stats = client.get("/api/stats").json()
    assert stats["total"] == 2
    assert stats["counts"]["new"] == 2


def test_pagination_and_period_filter(client):
    for index in range(55):
        client.post("/api/candidates", json={"url": f"https://youtu.be/AAAAAAA{index:04d}"})
    first = client.get("/api/candidates?stage=new&page=1&page_size=50").json()
    assert len(first["items"]) == 50
    assert first["total"] == 55
    assert first["pages"] == 2
    second = client.get("/api/candidates?stage=new&page=2&page_size=50").json()
    assert len(second["items"]) == 5
    today = client.get("/api/candidates?stage=new&period=today&page_size=50").json()
    assert today["total"] == 55