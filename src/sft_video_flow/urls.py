from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse


class InvalidVideoURL(ValueError):
    pass


@dataclass(frozen=True)
class NormalizedVideo:
    url: str
    provider: str
    video_id: str
    thumbnail_url: str | None


YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
VK_VIDEO = re.compile(r"^video-?\d+_\d+$")


def normalize_video_url(raw: str) -> NormalizedVideo:
    value = (raw or "").strip()
    if not value:
        raise InvalidVideoURL("Ссылка пустая.")
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"}:
        raise InvalidVideoURL("Поддерживаются только http и https.")

    if host in YOUTUBE_HOSTS:
        return _normalize_youtube(parsed, host)
    if host in {"vkvideo.ru", "www.vkvideo.ru", "vk.com", "www.vk.com"}:
        return _normalize_vk(parsed)
    raise InvalidVideoURL("Поддерживаются только YouTube и VK Video.")


def _normalize_youtube(parsed, host: str) -> NormalizedVideo:
    video_id = ""
    if host == "youtu.be":
        video_id = parsed.path.strip("/").split("/")[0]
    elif parsed.path.startswith("/shorts/"):
        raise InvalidVideoURL("YouTube Shorts не принимаются.")
    elif parsed.path.startswith("/live/"):
        raise InvalidVideoURL("Прямые трансляции не принимаются.")
    else:
        video_id = parse_qs(parsed.query).get("v", [""])[0]

    if not YOUTUBE_ID.match(video_id):
        raise InvalidVideoURL("Не удалось выделить корректный YouTube ID.")

    url = f"https://www.youtube.com/watch?v={video_id}"
    return NormalizedVideo(
        url=url,
        provider="youtube",
        video_id=video_id,
        thumbnail_url=f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
    )


def _normalize_vk(parsed) -> NormalizedVideo:
    parts = [p for p in parsed.path.split("/") if p]
    video_part = next((p for p in reversed(parts) if VK_VIDEO.match(p)), "")
    if not video_part:
        raise InvalidVideoURL("Не удалось выделить корректный VK Video ID.")
    return NormalizedVideo(
        url=f"https://vkvideo.ru/{video_part}",
        provider="vk",
        video_id=video_part,
        thumbnail_url=None,
    )