from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any

QUALITY_HEIGHTS = (1080, 720, 480)


def probe_media(path: Path, ffprobe: str | None = None) -> dict[str, Any]:
    executable = ffprobe or shutil.which("ffprobe") or "ffprobe"
    result = subprocess.run(
        [
            executable,
            "-v", "error",
            "-show_entries", "stream=codec_type,width,height:format=duration,format_name",
            "-of", "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    data = json.loads(result.stdout or "{}")
    video = next((stream for stream in data.get("streams", []) if stream.get("codec_type") == "video"), None)
    if not video or not video.get("width") or not video.get("height"):
        raise ValueError("В файле не найден видеопоток.")
    return {
        "width": int(video["width"]),
        "height": int(video["height"]),
        "duration": float((data.get("format") or {}).get("duration") or 0),
        "format": (data.get("format") or {}).get("format_name"),
    }


def quality_options(path: Path, ffprobe: str | None = None) -> list[dict[str, str]]:
    info = probe_media(path, ffprobe)
    options = [{
        "value": "original",
        "label": f"Максимум · {info['width']}×{info['height']}",
    }]
    options.extend(
        {"value": str(height), "label": f"{height}p"}
        for height in QUALITY_HEIGHTS
        if height < info["height"]
    )
    return options


class MediaQualityManager:
    """Create and cache lower-resolution playback copies on demand."""

    def __init__(self, cache_dir: Path, ffmpeg: str | None = None, ffprobe: str | None = None):
        self.cache_dir = Path(cache_dir) / "quality"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ffmpeg = ffmpeg or shutil.which("ffmpeg") or "ffmpeg"
        self.ffprobe = ffprobe or shutil.which("ffprobe") or "ffprobe"

    def options(self, path: Path) -> list[dict[str, str]]:
        return quality_options(path, self.ffprobe)

    def resolve(self, source: Path, quality: str | None = None) -> Path:
        source = Path(source).resolve()
        if not source.is_file():
            raise FileNotFoundError("Локальный видеофайл не найден.")
        selected = str(quality or "original").lower()
        if selected in {"original", "max", "source"}:
            return source
        try:
            height = int(selected)
        except ValueError as error:
            raise ValueError("Неизвестное качество видео.") from error
        if height not in QUALITY_HEIGHTS:
            raise ValueError("Неизвестное качество видео.")
        info = probe_media(source, self.ffprobe)
        if height >= info["height"]:
            return source
        stat = source.stat()
        cache_key = f"{source.name}-{stat.st_size}-{stat.st_mtime_ns}-{height}p"
        target = self.cache_dir / f"{uuid.uuid5(uuid.NAMESPACE_URL, str(source) + cache_key).hex}.mp4"
        if target.is_file() and target.stat().st_size > 0:
            return target
        temp = target.with_name(f".{target.stem}.{uuid.uuid4().hex}.tmp.mp4")
        command = [
            self.ffmpeg,
            "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source),
            "-map", "0:v:0", "-map", "0:a?",
            "-vf", f"scale=-2:{height}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            str(temp),
        ]
        try:
            subprocess.run(command, capture_output=True, text=True, check=True, timeout=900)
            if not temp.is_file() or temp.stat().st_size == 0:
                raise RuntimeError("FFmpeg не создал вариант видео.")
            probe_media(temp, self.ffprobe)
            temp.replace(target)
            return target
        except subprocess.CalledProcessError as error:
            detail = (error.stderr or "").strip().splitlines()
            raise RuntimeError(detail[-1] if detail else "Не удалось подготовить качество видео.") from error
        finally:
            temp.unlink(missing_ok=True)
