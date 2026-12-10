import subprocess

from sft_video_flow.review import ReviewManager


def test_review_cache_reuses_existing_segment(tmp_path, monkeypatch):
    manager = ReviewManager(tmp_path / "reviews")
    monkeypatch.setattr(manager, "_valid_video_file", lambda path: path.is_file())
    url = "https://www.youtube.com/watch?v=YzbOqMKmxf8"
    cached = manager._cache_segment(url, 1, 0.0, 8.0)
    cached.write_bytes(b"cached-video" * 500)
    job = tmp_path / "job"
    (job / "segments").mkdir(parents=True)

    linked = manager._download_segment(job, url, 1, 0.0, 8.0)

    assert linked.exists()
    assert linked.read_bytes() == cached.read_bytes()
    assert linked.stat().st_ino == cached.stat().st_ino


def test_review_cache_recovers_completed_temp_file(tmp_path, monkeypatch):
    manager = ReviewManager(tmp_path / "reviews")
    monkeypatch.setattr(manager, "_valid_video_file", lambda path: path.is_file())
    url = "https://www.youtube.com/watch?v=YzbOqMKmxf8"
    cached = manager._cache_segment(url, 1, 0.0, 8.0)
    temp = cached.with_suffix(".part.mp4")
    temp.write_bytes(b"completed-download" * 400)
    job = tmp_path / "job"
    (job / "segments").mkdir(parents=True)

    linked = manager._download_segment(job, url, 1, 0.0, 8.0)

    assert cached.exists()
    assert not temp.exists()
    assert linked.read_bytes() == cached.read_bytes()
    assert linked.stat().st_ino == cached.stat().st_ino


def test_review_cache_publishes_new_download_from_cache_directory(tmp_path, monkeypatch):
    manager = ReviewManager(tmp_path / "reviews")
    url = "https://www.youtube.com/watch?v=YzbOqMKmxf8"
    monkeypatch.setattr(manager, "_valid_video_file", lambda path: path.is_file())

    def fake_run(command, cwd, timeout):
        output = command[command.index("-o") + 1]
        with open(output, "wb") as video:
            video.write(b"downloaded-video" * 500)

        class Result:
            returncode = 0
            stdout = ""
            stderr = ""

        return Result()

    monkeypatch.setattr("sft_video_flow.review._run", fake_run)
    job = tmp_path / "job"
    (job / "segments").mkdir(parents=True)

    linked = manager._download_segment(job, url, 1, 0.0, 8.0)
    cached = manager._cache_segment(url, 1, 0.0, 8.0)

    assert cached.exists()
    assert linked.exists()
    assert linked.read_bytes() == cached.read_bytes()
    assert linked.stat().st_ino == cached.stat().st_ino


def test_review_cache_retries_timeout_with_fallback_format(tmp_path, monkeypatch):
    manager = ReviewManager(tmp_path / "reviews")
    url = "https://www.youtube.com/watch?v=YzbOqMKmxf8"
    monkeypatch.setattr(manager, "_valid_video_file", lambda path: path.is_file())
    calls = []

    def fake_run(command, cwd, timeout):
        calls.append(command)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(command, timeout)
        output = command[command.index("-o") + 1]
        with open(output, "wb") as video:
            video.write(b"fallback-download" * 500)

        class Result:
            returncode = 0
            stdout = ""
            stderr = ""

        return Result()

    monkeypatch.setattr("sft_video_flow.review._run", fake_run)
    job = tmp_path / "job"
    (job / "segments").mkdir(parents=True)

    linked = manager._download_segment(job, url, 1, 0.0, 8.0)

    assert len(calls) == 2
    assert "22+140/b" in calls[1]
    assert linked.exists()
