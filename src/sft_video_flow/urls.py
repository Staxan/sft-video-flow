from __future__ import annotations

import json
import re
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path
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
SERVICES_PATH = Path(__file__).with_name("import_services.json")


def import_services() -> list[dict[str, object]]:
    return json.loads(SERVICES_PATH.read_text(encoding="utf-8"))


def classify_url(raw: str) -> dict[str, str]:
    value = (raw or "").strip()
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme not in {"http", "https"} or not host or parsed.username or parsed.password:
        raise InvalidVideoURL("Укажите публичную ссылку http(s) без логина и пароля.")
    if host in YOUTUBE_HOSTS:
        return {"kind": "platform", "provider": _normalize_youtube(parsed, host).provider}
    if host in {"vkvideo.ru", "www.vkvideo.ru", "vk.com", "www.vk.com"}:
        return {"kind": "platform", "provider": _normalize_vk(parsed).provider}
    for service in import_services():
        if any(fnmatch(host, mask) for mask in service["hosts"]):
            return {"kind": "platform", "provider": str(service["provider"])}
    return {"kind": "direct_url", "provider": "direct"}


def normalize_video_url(raw: str) -> NormalizedVideo:
    value = (raw or "").strip()
    if not value:
        raise InvalidVideoURL("Ссылка пустая.")
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme not in {"http", "https"}:
        raise InvalidVideoURL("Поддерживаются только http и https.")
    if not host or parsed.username or parsed.password:
        raise InvalidVideoURL("Некорректный адрес или URL с учетными данными.")
    if host in YOUTUBE_HOSTS:
        return _normalize_youtube(parsed, host)
    if host in {"vkvideo.ru", "www.vkvideo.ru", "vk.com", "www.vk.com"}:
        return _normalize_vk(parsed)
    kind = classify_url(value)
    return NormalizedVideo(value, kind["provider"], value, None)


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