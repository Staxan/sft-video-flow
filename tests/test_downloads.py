from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from sft_video_flow.app import create_app


class FakeYoutubeDL:
    expected_url = "https://www.youtube.com/watch?v=A7kBN0rs1SI"

    def __init__(self, options):
        self.options = options

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def extract_info(self, url, download=True):
        assert url == self.expected_url
        assert download is True
        filename = self.options["outtmpl"].replace("%(ext)s", "mp4")
        Path(filename).write_bytes(b"mock-video-content")
        return {"id": "A7kBN0rs1SI", "ext": "mp4"}

    def prepare_filename(self, info):
        return self.options["outtmpl"].replace("%(ext)s", info["ext"])


def test_download_endpoint_persists_and_serves_mocked_video(tmp_path, monkeypatch):
    monkeypatch.setattr("sft_video_flow.downloads.YoutubeDL", FakeYoutubeDL)
    app = create_app({"data_dir": tmp_path, "demo": False, "enrich_metadata": False})
    with TestClient(app) as client:
        candidate = client.post(
            "/api/candidates",
            json={"url": "https://youtu.be/A7kBN0rs1SI"},
        ).json()

        response = client.post(f"/api/candidates/{candidate['id']}/download")
        assert response.status_code == 202, response.text

        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            candidate = client.get(f"/api/candidates/{candidate['id']}").json()
            if candidate["download_status"] in {"downloaded", "failed"}:
                break
            time.sleep(0.01)

        assert candidate["download_status"] == "downloaded"
        assert candidate["download_progress"] == 100
        assert Path(candidate["file_path"]).read_bytes() == b"mock-video-content"
        media = client.get(f"/api/candidates/{candidate['id']}/media")
        assert media.status_code == 200
        assert media.content == b"mock-video-content"


def test_download_endpoint_allows_direct_media_url(tmp_path, monkeypatch):
    direct_url = "https://media.example.com/sample.mp4?token=test"
    monkeypatch.setattr(FakeYoutubeDL, "expected_url", direct_url)
    monkeypatch.setattr("sft_video_flow.downloads.YoutubeDL", FakeYoutubeDL)
    app = create_app({"data_dir": tmp_path, "demo": False, "enrich_metadata": False})
    with TestClient(app) as client:
        candidate = client.post("/api/candidates", json={"url": direct_url}).json()
        response = client.post(f"/api/candidates/{candidate['id']}/download")
        assert response.status_code == 202, response.text

        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            candidate = client.get(f"/api/candidates/{candidate['id']}").json()
            if candidate["download_status"] in {"downloaded", "failed"}:
                break
            time.sleep(0.01)

        assert candidate["download_status"] == "downloaded"
        assert Path(candidate["file_path"]).read_bytes() == b"mock-video-content"
        media = client.get(f"/api/candidates/{candidate['id']}/media")
        assert media.status_code == 200
        assert media.content == b"mock-video-content"
