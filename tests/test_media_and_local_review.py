from __future__ import annotations

import subprocess
import time
from pathlib import Path

from fastapi.testclient import TestClient

from sft_video_flow.app import create_app
from sft_video_flow.media import MediaQualityManager, probe_media
from sft_video_flow.review import ReviewManager


def make_video(path: Path, duration: int = 10) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size=1280x720:rate=10:duration={duration}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=90,
    )
    return path


def test_quality_variants_preserve_maximum_and_make_smaller_copy(tmp_path):
    source = make_video(tmp_path / "source.mp4", duration=2)
    manager = MediaQualityManager(tmp_path / "media")

    options = manager.options(source)
    assert options[0] == {"value": "original", "label": "Максимум · 1280×720"}
    assert {item["value"] for item in options} == {"original", "480"}
    assert manager.resolve(source, "original") == source.resolve()

    smaller = manager.resolve(source, "480")
    assert smaller.is_file()
    assert probe_media(smaller)["height"] <= 480
    assert manager.resolve(source, "480") == smaller


def test_local_downloaded_file_review_uses_ffmpeg_not_yt_dlp(tmp_path, monkeypatch):
    source = make_video(tmp_path / "downloaded.mkv", duration=10)
    manager = ReviewManager(tmp_path / "reviews")
    monkeypatch.setattr(manager, "_duration", lambda *_args: (_ for _ in ()).throw(AssertionError("remote duration used")))
    monkeypatch.setattr(manager, "_block_scores", lambda *_args: [])
    candidate = {
        "id": "c_localtest",
        "title": "Local download",
        "canonical_url": "https://media.example/video.mkv",
        "source_type": "download",
        "download_status": "downloaded",
        "file_path": str(source),
        "duration_ms": None,
        "thumbnail_url": None,
    }

    job = manager.start(candidate)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        job = manager.get(job["id"])
        if job["status"] in {"ready", "failed"}:
            break
        time.sleep(0.05)

    assert job is not None
    assert job["status"] == "ready", job.get("error")
    assert len(job["segments"]) == 2
    assert job["quality_options"][0]["value"] == "original"
    for segment in job["segments"]:
        path = manager.segment_path(job["id"], segment["file"])
        assert path and probe_media(path)["duration"] > 0
    log = (manager.root / job["id"] / "job.log").read_text(encoding="utf-8")
    assert "source=local" in log
    manager._executor.shutdown(wait=True)


def test_candidate_media_quality_endpoint_is_inline(tmp_path):
    source = make_video(tmp_path / "source.mp4", duration=2)
    app = create_app({"data_dir": tmp_path / "app", "demo": False, "enrich_metadata": False})
    item = app.state.repo.create_local_candidate(str(source), source.name)
    with TestClient(app) as client:
        options = client.get(f"/api/candidates/{item['id']}/media/qualities")
        assert options.status_code == 200
        assert options.json()["items"][0]["value"] == "original"

        original = client.get(f"/api/candidates/{item['id']}/media")
        assert original.status_code == 200
        assert original.headers["content-disposition"].startswith("inline")
        assert original.content == source.read_bytes()

        lower = client.get(f"/api/candidates/{item['id']}/media?quality=480")
        assert lower.status_code == 200
        assert lower.headers["content-disposition"].startswith("inline")
        assert lower.content != original.content


def test_remote_duration_reports_extractor_failure_instead_of_zero(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    import sft_video_flow.review as review_module

    manager = ReviewManager(tmp_path / "reviews")
    monkeypatch.setattr(
        review_module,
        "_run",
        lambda *_args, **_kwargs: CompletedProcess([], 1, "", "Sign in to confirm you’re not a bot"),
    )

    try:
        manager._duration("https://www.youtube.com/watch?v=VC5Ix_b5-s4")
    except RuntimeError as error:
        assert "youtube.com" in str(error)
        assert "Sign in to confirm" in str(error)
    else:
        raise AssertionError("duration failure should preserve extractor diagnostics")
    finally:
        manager._executor.shutdown(wait=True)


def test_remote_direct_duration_falls_back_to_ffprobe(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    import sft_video_flow.review as review_module

    manager = ReviewManager(tmp_path / "reviews")
    calls = []

    def fake_run(command, *_args, **_kwargs):
        calls.append(command)
        if "yt_dlp" in command:
            return CompletedProcess(command, 1, "", "direct extractor failed")
        return CompletedProcess(command, 0, "30.051000\n", "")

    monkeypatch.setattr(review_module, "_run", fake_run)
    try:
        assert manager._duration("https://media.example/video.mkv") == 30.051
        assert len(calls) == 2
        assert calls[1][0] == manager.ffprobe
    finally:
        manager._executor.shutdown(wait=True)


def test_youtube_duration_uses_chrome_cookies_only_for_youtube(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    import sft_video_flow.review as review_module

    manager = ReviewManager(tmp_path / "reviews")
    calls = []

    def fake_run(command, *_args, **_kwargs):
        calls.append(command)
        return CompletedProcess(command, 0, "12.5\n", "")

    monkeypatch.setattr(review_module, "_run", fake_run)
    try:
        assert manager._duration("https://www.youtube.com/watch?v=tnKgmUyaKwc") == 12.5
        assert "--cookies-from-browser" in calls[-1]
        assert calls[-1][calls[-1].index("--cookies-from-browser") + 1] == "chrome"

        assert manager._duration("https://media.example/video.mp4") == 12.5
        assert "--cookies-from-browser" not in calls[-1]
    finally:
        manager._executor.shutdown(wait=True)


def test_youtube_segment_download_uses_chrome_cookies(tmp_path, monkeypatch):
    from subprocess import CompletedProcess

    import sft_video_flow.review as review_module

    manager = ReviewManager(tmp_path / "reviews")
    job_dir = tmp_path / "job"
    (job_dir / "segments").mkdir(parents=True)
    calls = []

    def fake_run(command, *_args, **_kwargs):
        calls.append(command)
        target = Path(command[command.index("-o") + 1])
        target.write_bytes(b"test-video-bytes")
        return CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(review_module, "_run", fake_run)
    monkeypatch.setattr(manager, "_valid_video_file", lambda path: path.is_file() and path.stat().st_size > 0)
    try:
        segment = manager._download_segment(
            job_dir,
            "https://www.youtube.com/watch?v=tnKgmUyaKwc",
            1,
            0.0,
            8.0,
        )
        assert segment.is_file()
        assert "--cookies-from-browser" in calls[0]
        assert calls[0][calls[0].index("--cookies-from-browser") + 1] == "chrome"
    finally:
        manager._executor.shutdown(wait=True)
