from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from .urls import normalize_video_url


@dataclass(frozen=True)
class VideoMetadata:
    title: str | None = None
    channel_name: str | None = None
    channel_id: str | None = None
    channel_url: str | None = None


def _youtube_channel(author_url: str | None) -> tuple[str | None, str | None]:
    if not author_url:
        return None, None
    path = urlparse(author_url).path.strip("/")
    if not path:
        return None, author_url
    channel_id = path.split("/")[-1].removeprefix("@")
    return channel_id or None, author_url


def fetch_youtube_metadata(url: str, timeout: float = 2.5) -> VideoMetadata:
    """Fetch title and channel from YouTube oEmbed without an API key."""
    try:
        normalized = normalize_video_url(url)
    except ValueError:
        return VideoMetadata()
    if normalized.provider != "youtube":
        return VideoMetadata()
    endpoint = (
        "https://www.youtube.com/oembed?format=json&url="
        + quote(normalized.url, safe="")
    )
    request = Request(endpoint, headers={"User-Agent": "KADR/0.1"})
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, json.JSONDecodeError):
        return VideoMetadata()
    channel_id, channel_url = _youtube_channel(payload.get("author_url"))
    title = (payload.get("title") or "").strip() or None
    channel_name = (payload.get("author_name") or "").strip() or None
    return VideoMetadata(
        title=title,
        channel_name=channel_name,
        channel_id=channel_id,
        channel_url=channel_url,
    )


def split_urls(raw: str) -> list[str]:
    """Extract unique http(s) links from pasted text, preserving order."""
    found = re.findall(r"https?://[^\s,;]+", raw)
    result: list[str] = []
    seen: set[str] = set()
    for value in found:
        value = value.rstrip(").]}\"'")
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result
