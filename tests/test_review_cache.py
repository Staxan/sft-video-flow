from sft_video_flow.review import ReviewManager


def test_review_cache_reuses_existing_segment(tmp_path):
    manager = ReviewManager(tmp_path / "reviews")
    url = "https://www.youtube.com/watch?v=YzbOqMKmxf8"
    cached = manager._cache_segment(url, 1, 0.0, 8.0)
    cached.write_bytes(b"cached-video" * 500)
    job = tmp_path / "job"
    (job / "segments").mkdir(parents=True)

    linked = manager._download_segment(job, url, 1, 0.0, 8.0)

    assert linked.exists()
    assert linked.read_bytes() == cached.read_bytes()
    assert linked.stat().st_ino == cached.stat().st_ino
