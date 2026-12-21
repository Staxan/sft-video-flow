from __future__ import annotations

import pytest

from sft_video_flow.urls import InvalidVideoURL, classify_url, normalize_video_url


def test_youtube_watch_is_normalized():
    result = normalize_video_url("https://www.youtube.com/watch?v=A7kBN0rs1SI&t=42s&list=PL123")
    assert result.url == "https://www.youtube.com/watch?v=A7kBN0rs1SI"
    assert result.provider == "youtube"
    assert result.video_id == "A7kBN0rs1SI"


def test_youtu_be_is_normalized():
    result = normalize_video_url("https://youtu.be/CQZAh1zk2fM?si=abc")
    assert result.url == "https://www.youtube.com/watch?v=CQZAh1zk2fM"


def test_shorts_are_rejected():
    with pytest.raises(InvalidVideoURL, match="Shorts"):
        normalize_video_url("https://www.youtube.com/shorts/A7kBN0rs1SI")


def test_live_is_rejected():
    with pytest.raises(InvalidVideoURL, match="трансляции"):
        normalize_video_url("https://www.youtube.com/live/A7kBN0rs1SI")


def test_vk_playlist_is_normalized():
    result = normalize_video_url("https://vkvideo.ru/playlist/-214322196_4/video-214322196_456239658")
    assert result.url == "https://vkvideo.ru/video-214322196_456239658"
    assert result.provider == "vk"


def test_unknown_host_is_rejected():
    result = classify_url("https://example.com/watch?v=A7kBN0rs1SI")
    assert result == {"kind": "direct_url", "provider": "direct"}