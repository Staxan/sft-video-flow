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
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    resolution_label: str | None = None


def resolution_label(height: int | None) -> str | None:
    if not height:
        return None
    if height >= 2160:
        return "4K"
    if height >= 1440:
        return "2K"
    return f"{height}p"


def _page_metadata(html: str) -> VideoMetadata | None:
    match = re.search(r"ytInitialPlayerResponse\s*=\s*(\{.+?\});", html, re.DOTALL)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
    except json.JSONDecodeError:
        return None
    details = payload.get("videoDetails") or {}
    formats = (payload.get("streamingData") or {}).get("adaptiveFormats") or []
    heights = [int(item["height"]) for item in formats if item.get("height")]
    best_height = max(heights) if heights else None
    best_width = None
    if best_height:
        for item in formats:
            if item.get("height") == best_height and item.get("width"):
                best_width = int(item["width"])
                break
    channel_id = (details.get("channelId") or "").strip() or None
    channel_url = f"https://www.youtube.com/channel/{channel_id}" if channel_id else None
    seconds = details.get("lengthSeconds")
    duration_ms = int(float(seconds) * 1000) if seconds else None
    title = (details.get("title") or "").strip() or None
    channel_name = (details.get("author") or "").strip() or None
    return VideoMetadata(
        title=title,
        channel_name=channel_name,
        channel_id=channel_id,
        channel_url=channel_url,
        duration_ms=duration_ms,
        width=best_width,
        height=best_height,
        resolution_label=resolution_label(best_height),
    )


def fetch_youtube_metadata(url: str, timeout: float = 5.0) -> VideoMetadata:
    """Fetch title, channel, duration and available resolution without an API key."""
    try:
        normalized = normalize_video_url(url)
    except ValueError:
        return VideoMetadata()
    if normalized.provider != "youtube":
        return VideoMetadata()
    request = Request(
        normalized.url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            html = response.read().decode("utf-8", errors="replace")
    except OSError:
        html = ""
    page_metadata = _page_metadata(html) if html else None
    if page_metadata and page_metadata.title:
        return page_metadata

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


def _youtube_channel(author_url: str | None) -> tuple[str | None, str | None]:
    if not author_url:
        return None, None
    path = urlparse(author_url).path.strip("/")
    if not path:
        return None, author_url
    channel_id = path.split("/")[-1].removeprefix("@")
    return channel_id or None, author_url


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
