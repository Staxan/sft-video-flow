from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .artifact_analysis import group_block_events, rule_summary, sensitivity_config
from .media import quality_options
from .urls import classify_url

MAX_REVIEW_SECONDS = 300
REPORT_ZOOM_FACTOR = 2.0
REPORT_MAX_ZOOM_BOXES = 6
SEGMENT_SECONDS = 8.0
MAX_SEGMENTS = 12
GRID_COLS = 8
GRID_ROWS = 6


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _pct(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * fraction)))
    return ordered[index]


def _run(command: list[str], cwd: Path, timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _yt_dlp_auth_args(url: str) -> list[str]:
    """Use the signed-in WSL Chrome profile only for YouTube requests."""
    try:
        provider = classify_url(url)["provider"]
    except ValueError:
        return []
    return ["--cookies-from-browser", "chrome"] if provider == "youtube" else []


class ReviewManager:
    """Build short review playlists and score blockiness with ffmpeg."""

    def __init__(
        self,
        root: Path,
        max_workers: int = 2,
        on_complete: Callable[[str, dict[str, Any]], None] | None = None,
        sensitivity: str = "standard",
    ) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.cache_root = self.root / "cache"
        self.cache_root.mkdir(parents=True, exist_ok=True)
        self.ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        self.ffprobe = shutil.which("ffprobe") or "ffprobe"
        self.sensitivity = sensitivity if sensitivity in {"low", "standard", "high"} else "standard"
        self.max_duration_seconds = MAX_REVIEW_SECONDS
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._on_complete = on_complete
        self._executor = ThreadPoolExecutor(max_workers=max_workers)

    def start(self, candidate: dict[str, Any]) -> dict[str, Any]:
        job_id = "r_" + uuid.uuid4().hex[:12]
        job_dir = self.root / job_id
        (job_dir / "segments").mkdir(parents=True, exist_ok=True)
        job: dict[str, Any] = {
            "id": job_id,
            "candidate_id": candidate["id"],
            "title": candidate.get("title") or "Видео",
            "url": candidate["canonical_url"],
            "thumbnail_url": candidate.get("thumbnail_url"),
            "status": "queued",
            "phase": "В очереди",
            "progress": 0,
            "error": None,
            "created_at": _now(),
            "duration": 0.0,
            "segments": [],
            "findings": [],
            "artifact_summary": {},
            "sensitivity": self.sensitivity,
            "timeline": [],
            "max_duration": self.max_duration_seconds,
        }
        with self._lock:
            self._jobs[job_id] = job
        self._executor.submit(self._run, job_id, candidate, job_dir)
        return copy.deepcopy(job)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                return copy.deepcopy(job)
        path = self.root / job_id / "review.json"
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
        return None

    def segment_path(self, job_id: str, filename: str) -> Path | None:
        if not re.fullmatch(r"seg_\d{2}\.(mp4|webm|mkv)", filename):
            return None
        path = self.root / job_id / "segments" / filename
        if not path.is_file() or path.stat().st_size < 1024:
            return None
        return path

    def _update(self, job_id: str, **changes: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.update(changes)

    def _write(self, job_id: str) -> None:
        with self._lock:
            job = copy.deepcopy(self._jobs.get(job_id) or {})
        if job:
            path = self.root / job_id / "review.json"
            path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")

    def _duration(self, url: str, fallback: float = 0.0) -> float:
        command = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--no-playlist",
            "--skip-download",
            "--no-warnings",
            "--js-runtimes",
            "node",
            "--remote-components",
            "ejs:github",
            *_yt_dlp_auth_args(url),
            "--socket-timeout",
            "20",
            "--print",
            "%(duration)s",
            url,
        ]
        diagnostic = "yt-dlp не вернул длительность"
        try:
            result = _run(command, self.root, 60)
            for line in reversed(result.stdout.splitlines()):
                try:
                    value = float(line.strip())
                    if math.isfinite(value) and value > 0:
                        return value
                except ValueError:
                    continue
            detail = (result.stderr or result.stdout or "").strip().splitlines()
            if detail:
                diagnostic = detail[-1][:400]
        except subprocess.TimeoutExpired:
            diagnostic = "yt-dlp не ответил за 60 секунд"
        except OSError as error:
            diagnostic = f"yt-dlp не запустился: {error}"

        if fallback > 0 and math.isfinite(fallback):
            return fallback

        try:
            if classify_url(url)["kind"] == "direct_url":
                probe = _run(
                    [
                        self.ffprobe,
                        "-v", "error",
                        "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1",
                        url,
                    ],
                    self.root,
                    30,
                )
                value = float(probe.stdout.strip()) if probe.returncode == 0 else 0
                if math.isfinite(value) and value > 0:
                    return value
                probe_detail = (probe.stderr or "").strip().splitlines()
                if probe_detail:
                    diagnostic = probe_detail[-1][:400]
        except (ValueError, OSError, subprocess.TimeoutExpired) as error:
            diagnostic = str(error)[:400] or diagnostic

        host = urlparse(url).hostname or "ссылки"
        raise RuntimeError(f"Не удалось получить длительность с {host}: {diagnostic}")

    def _local_duration(self, path: Path) -> float:
        command = [
            self.ffprobe,
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
        result = _run(command, path.parent, 30)
        if result.returncode != 0:
            detail = (result.stderr or "").strip().splitlines()
            raise RuntimeError(detail[-1] if detail else "не удалось прочитать длительность локального видео")
        try:
            duration = float(result.stdout.strip())
        except ValueError as error:
            raise RuntimeError("не удалось прочитать длительность локального видео") from error
        if not math.isfinite(duration) or duration <= 0:
            raise RuntimeError("у локального видео некорректная длительность")
        return duration

    def _download_local_segment(
        self,
        job_dir: Path,
        source: Path,
        index: int,
        start: float,
        end: float,
        timeout: int = 180,
    ) -> Path:
        source = source.resolve()
        stat = source.stat()
        source_key = f"local:{source}:{stat.st_size}:{stat.st_mtime_ns}"
        cached = self._cache_segment(source_key, index, start, end)
        if self._valid_video_file(cached):
            return self._link_cached_segment(cached, job_dir, index)
        cached.unlink(missing_ok=True)
        temp_target = cached.with_suffix(".part.mp4")
        temp_target.unlink(missing_ok=True)
        command = [
            self.ffmpeg,
            "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(source),
            "-ss", f"{start:.3f}",
            "-t", f"{end - start:.3f}",
            "-map", "0:v:0", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart",
            str(temp_target),
        ]
        result = _run(command, job_dir, timeout)
        if result.returncode != 0 or not self._valid_video_file(temp_target):
            temp_target.unlink(missing_ok=True)
            detail = (result.stderr or result.stdout or "").strip().splitlines()
            raise RuntimeError(detail[-1] if detail else "FFmpeg не создал сегмент из локального файла")
        temp_target.replace(cached)
        return self._link_cached_segment(cached, job_dir, index)

    @staticmethod
    def _plan(duration: float) -> list[tuple[float, float]]:
        count = min(MAX_SEGMENTS, max(2, math.ceil(duration / SEGMENT_SECONDS)))
        length = min(SEGMENT_SECONDS, duration / count)
        step = duration / count
        ranges: list[tuple[float, float]] = []
        for index in range(count):
            center = (index + 0.5) * step
            start = max(0.0, min(duration - length, center - length / 2))
            ranges.append((round(start, 3), round(start + length, 3)))
        return ranges

    def _cache_dir(self, url: str) -> Path:
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]
        return self.cache_root / key

    def _cache_segment(self, url: str, index: int, start: float, end: float) -> Path:
        cache_dir = self._cache_dir(url)
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir / f"seg_{index:02d}_{start:.3f}_{end:.3f}.mp4"

    def _link_cached_segment(self, cached: Path, job_dir: Path, index: int) -> Path:
        target = job_dir / "segments" / f"seg_{index:02d}.mp4"
        target.unlink(missing_ok=True)
        try:
            target.hardlink_to(cached)
        except OSError:
            shutil.copy2(cached, target)
        return target

    def _valid_video_file(self, path: Path) -> bool:
        if not path.is_file() or path.stat().st_size < 4096:
            return False
        probe = [
            self.ffprobe,
            "-hide_banner",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,width,height:format=duration",
            "-of",
            "json",
            str(path),
        ]
        try:
            result = _run(probe, path.parent, 20)
            info = json.loads(result.stdout or "{}")
            streams = info.get("streams") or []
            duration = float((info.get("format") or {}).get("duration") or 0)
            return result.returncode == 0 and bool(streams) and duration > 0
        except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
            return False

    def _download_segment(
        self,
        job_dir: Path,
        url: str,
        index: int,
        start: float,
        end: float,
        timeout: int = 120,
    ) -> Path:
        cached = self._cache_segment(url, index, start, end)
        temp_target = cached.with_suffix(".part.mp4")
        if self._valid_video_file(cached):
            return self._link_cached_segment(cached, job_dir, index)
        cached.unlink(missing_ok=True)
        # yt-dlp appends its own .part suffix to an output ending in .part.mp4.
        # Recover a complete file left by an interrupted publish step.
        leftovers = sorted(cached.parent.glob(f"{temp_target.name}*"))
        leftovers = [path for path in leftovers if self._valid_video_file(path)]
        if leftovers:
            leftovers[0].replace(cached)
            return self._link_cached_segment(cached, job_dir, index)
        for leftover in cached.parent.glob(f"{temp_target.name}*"):
            leftover.unlink(missing_ok=True)
        temp_target.unlink(missing_ok=True)
        command = [
            sys.executable,
            "-m",
            "yt_dlp",
            "--no-playlist",
            "--no-progress",
            "--newline",
            "--js-runtimes",
            "node",
            "--remote-components",
            "ejs:github",
            *_yt_dlp_auth_args(url),
            "--socket-timeout",
            "20",
            "--retries",
            "2",
            "--fragment-retries",
            "20",
            "--download-sections",
            f"*{start:.3f}-{end:.3f}",
            "-f",
            "232+140/22+140/b",
            "--merge-output-format",
            "mp4",
            "-o",
            str(temp_target),
            url,
        ]
        try:
            result = _run(command, job_dir, timeout)
        except subprocess.TimeoutExpired:
            temp_target.unlink(missing_ok=True)
            fallback = command.copy()
            format_index = fallback.index("232+140/22+140/b")
            fallback[format_index] = "22+140/b"
            try:
                result = _run(fallback, job_dir, max(180, timeout))
            except subprocess.TimeoutExpired as second_error:
                raise RuntimeError(
                    f"тайм-аут скачивания {start:.3f}-{end:.3f} сек. "
                    "Повтор с резервным форматом также не завершился."
                ) from second_error
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "").strip().splitlines()
            raise RuntimeError(message[-1] if message else "не удалось скачать фрагмент")
        files = sorted(cached.parent.glob(f"{temp_target.name}*"))
        files = [path for path in files if self._valid_video_file(path)]
        if not files:
            detail = (result.stderr or result.stdout or "").strip().splitlines()
            reason = detail[-1] if detail else "yt-dlp не создал валидный mp4"
            raise RuntimeError(f"не удалось сохранить фрагмент в кэш: {reason}")
        files[0].replace(cached)
        return self._link_cached_segment(cached, job_dir, index)

    def _block_scores(self, segment: Path, source_start: float) -> list[dict[str, float]]:
        meta_name = f"{segment.stem}.blocks.txt"
        filter_value = (
            "blockdetect=period_min=8:period_max=32:planes=1,"
            f"metadata=print:file={meta_name}"
        )
        command = [
            self.ffmpeg,
            "-hide_banner",
            "-v",
            "error",
            "-i",
            segment.name,
            "-vf",
            filter_value,
            "-an",
            "-f",
            "null",
            "-",
        ]
        result = _run(command, segment.parent, 180)
        meta_path = segment.parent / meta_name
        if result.returncode != 0 and not meta_path.exists():
            raise RuntimeError("ffmpeg blockdetect не отработал")
        points: list[dict[str, float]] = []
        current_time: float | None = None
        for line in meta_path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("frame:"):
                match = re.search(r"pts_time:([0-9.]+)", line)
                if match:
                    current_time = float(match.group(1))
            elif line.startswith("lavfi.block="):
                try:
                    score = float(line.split("=", 1)[1])
                except ValueError:
                    continue
                if current_time is not None and math.isfinite(score):
                    points.append({"time": round(source_start + current_time, 3), "score": score})
        meta_path.unlink(missing_ok=True)
        return points

    def _segment_size(self, segment: Path) -> tuple[int, int]:
        probe = [
            self.ffprobe,
            "-hide_banner",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0",
            str(segment),
        ]
        result = _run(probe, segment.parent, 20)
        try:
            source_w, source_h = (int(part) for part in result.stdout.strip().split(",")[:2])
            return source_w, source_h
        except (TypeError, ValueError):
            return 0, 0

    def _cell_score(
        self,
        segment: Path,
        row: int,
        col: int,
        source_w: int,
        source_h: int,
        period: int,
    ) -> float:
        """Mean blockdetect score for one grid cell of a segment."""
        if source_w <= 0 or source_h <= 0:
            return 0.0
        cell_w = max(2, (source_w // GRID_COLS) // 2 * 2)
        cell_h = max(2, (source_h // GRID_ROWS) // 2 * 2)
        meta = segment.parent / f"cell_{row}_{col}_{period}.txt"
        filter_value = (
            f"crop={cell_w}:{cell_h}:{col * cell_w}:{row * cell_h},"
            f"blockdetect=period_min={period}:period_max={period}:planes=1,"
            f"metadata=print:file={meta.name}"
        )
        command = [
            self.ffmpeg,
            "-hide_banner",
            "-v",
            "error",
            "-i",
            str(segment),
            "-vf",
            filter_value,
            "-f",
            "null",
            "-",
        ]
        _run(command, segment.parent, 60)
        if not meta.exists():
            return 0.0
        scores: list[float] = []
        for line in meta.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("lavfi.block="):
                try:
                    scores.append(float(line.split("=", 1)[1]))
                except ValueError:
                    pass
        meta.unlink(missing_ok=True)
        return statistics.fmean(scores) if scores else 0.0

    def _boxes_for_segment(self, segment: Path) -> list[dict[str, Any]]:
        source_w, source_h = self._segment_size(segment)
        periods = (8, 16, 32)
        cells: list[tuple[int, int, dict[int, float]]] = []
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = {
                pool.submit(self._cell_score, segment, row, col, source_w, source_h, period): (row, col, period)
                for row in range(GRID_ROWS)
                for col in range(GRID_COLS)
                for period in periods
            }
            grouped: dict[tuple[int, int], dict[int, float]] = {}
            for future in as_completed(futures):
                row, col, period = futures[future]
                grouped.setdefault((row, col), {})[period] = future.result()
        cells = [(row, col, values) for (row, col), values in grouped.items()]
        if not cells:
            return []
        medians = {
            period: statistics.median([values.get(period, 0.0) for _, _, values in cells])
            for period in periods
        }
        hot: list[tuple[int, int, float, list[int]]] = []
        for row, col, values in cells:
            active = [
                period for period in periods
                if values.get(period, 0.0) >= max(1.01, medians[period] * 1.06)
            ]
            if len(active) >= 2:
                score = statistics.fmean(values[period] for period in active)
                hot.append((row, col, score, active))
        if not hot:
            return []
        hot = sorted(hot, key=lambda item: item[2], reverse=True)[:12]
        boxes: list[dict[str, Any]] = []
        for row in range(GRID_ROWS):
            columns = sorted(col for r, col, _, _ in hot if r == row)
            if not columns:
                continue
            start = columns[0]
            previous = columns[0]
            for col in columns[1:] + [None]:
                if col is not None and col == previous + 1:
                    previous = col
                    continue
                row_scores = [score for r, c, score, _ in hot if r == row and start <= c <= previous]
                active_periods = sorted({period for r, c, _, periods_used in hot if r == row and start <= c <= previous for period in periods_used})
                row_scores = [s for s in row_scores if math.isfinite(s)] or [0.0]
                boxes.append(
                    {
                        "x": round(start / GRID_COLS, 4),
                        "y": round(row / GRID_ROWS, 4),
                        "w": round((previous - start + 1) / GRID_COLS, 4),
                        "h": round(1 / GRID_ROWS, 4),
                        "score": round(max(row_scores), 4),
                        "periods": active_periods,
                        "persistence": 0.0,
                        "texture_contrast": round(max(row_scores), 4),
                    }
                )
                if col is not None:
                    start = col
                    previous = col
        boxes.sort(key=lambda item: item["score"], reverse=True)
        return boxes[:5]

    def shot_path(self, job_id: str, filename: str) -> Path | None:
        if not re.fullmatch(r"seg_\d{2}_(orig|boxed|zoom)\.png", filename):
            return None
        path = self.root / job_id / "shots" / filename
        return path if path.is_file() else None

    def _render_segment_shots(
        self,
        job_id: str,
        segment: dict[str, Any],
        source_path: Path,
        boxes: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Скриншоты сегмента: оригинал, кадр с красными рамками и zoom."""
        shots_dir = self.root / job_id / "shots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        shots: list[dict[str, Any]] = []
        pid = segment.get("index")
        if not pid or not source_path.is_file():
            return shots
        w, h = self._segment_size(source_path)
        if w <= 0 or h <= 0:
            return shots
        first_frame = str(source_path)

        def shot(kind: str, vf: str | None) -> None:
            name = f"seg_{pid:02d}_{kind}.png"
            target = shots_dir / name
            command = [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", first_frame, "-frames:v", "1"]
            if vf:
                command += ["-vf", vf]
            command += ["-f", "image2", str(target)]
            result = _run(command, source_path.parent, 60)
            if result.returncode == 0 and target.is_file():
                shots.append(
                    {
                        "kind": kind,
                        "file": name,
                        "url": f"/api/reviews/{job_id}/shots/{name}",
                        "boxed": kind != "orig",
                        "zoomed": kind == "zoom",
                    }
                )

        shot("orig", None)
        if boxes:
            draw: list[str] = []
            for box in boxes[:6]:
                x = int(box["x"] * w)
                y = int(box["y"] * h)
                bw = max(4, int(box["w"] * w))
                bh = max(4, int(box["h"] * h))
                draw.append(f"drawbox=x={x}:y={y}:w={bw}:h={bh}:color=red@0.9:t=max(3\\,{max(3, w // 240)})")
            shot("boxed", ",".join(draw))
            box = boxes[0]
            x = max(0, int(box["x"] * w))
            y = max(0, int(box["y"] * h))
            bw = max(8, min(w - x, int(box["w"] * w)))
            bh = max(8, min(h - y, int(box["h"] * h)))
            shot("zoom", f"crop={bw}:{bh}:{x}:{y},scale={bw * 2}:{bh * 2}:flags=neighbor")
        return shots

    def report(self, job_id: str) -> dict[str, Any]:
        job = self.get(job_id) or {}
        summary = job.get("artifact_summary") or {}
        return {
            "job_id": job_id,
            "title": job.get("title"),
            "url": job.get("url"),
            "duration": job.get("duration"),
            "status": job.get("status"),
            "sensitivity": job.get("sensitivity"),
            "summary": summary,
            "verdict": summary.get("verdict"),
            "exceeds_20_percent": summary.get("exceeds_20_percent"),
            "findings": job.get("findings") or [],
            "segments": job.get("segments") or [],
            "shots": job.get("shots") or [],
        }

    def _run(self, job_id: str, candidate: dict[str, Any], job_dir: Path) -> None:
        def note(message: str) -> None:
            try:
                with (job_dir / "job.log").open("a", encoding="utf-8") as handle:
                    handle.write(f"{_now()} {message}\n")
            except OSError:
                pass

        note("start")
        try:
            self._update(job_id, status="downloading", phase="Получаю длительность", progress=2)
            note("duration")
            local_source = None
            local_candidate = candidate.get("source_type") in {"download", "local_upload"} or candidate.get("download_status") == "downloaded"
            if local_candidate:
                file_path = candidate.get("file_path")
                if not file_path or not Path(file_path).is_file():
                    raise RuntimeError("Скачанный локальный видеофайл не найден. Проверь скачивание и повтори запуск.")
                local_source = Path(file_path)
            fallback = float(candidate.get("duration_ms") or 0) / 1000
            duration = self._local_duration(local_source) if local_source else self._duration(candidate["canonical_url"], fallback)
            note(f"duration={duration}; source={'local' if local_source else 'remote'}")
            if duration <= 0:
                raise RuntimeError("не удалось определить длительность видео")
            if duration > self.max_duration_seconds:
                raise RuntimeError(
                    f"Видео длиннее {self.max_duration_seconds // 60} минут. "
                    "Измените лимит длительности в настройках проверки."
                )
            if duration < 5:
                raise RuntimeError("Видео короче 5 секунд")
            ranges = self._plan(duration)
            self._update(
                job_id,
                duration=round(duration, 3),
                progress=4,
                phase="Нарезаю локальный файл" if local_source else "Скачиваю фрагменты",
            )
            note(f"ranges={len(ranges)}")

            downloaded: list[tuple[int, float, float, Path]] = []
            with ThreadPoolExecutor(max_workers=min(4, len(ranges))) as pool:
                if local_source:
                    futures = {
                        pool.submit(self._download_local_segment, job_dir, local_source, index, start, end):
                        (index, start, end)
                        for index, (start, end) in enumerate(ranges, start=1)
                    }
                else:
                    futures = {
                        pool.submit(self._download_segment, job_dir, candidate["canonical_url"], index, start, end):
                        (index, start, end)
                        for index, (start, end) in enumerate(ranges, start=1)
                    }
                for future in as_completed(futures):
                    index, start, end = futures[future]
                    path = future.result()
                    downloaded.append((index, start, end, path))
                    done = len(downloaded)
                    self._update(
                        job_id,
                        progress=4 + int(62 * done / len(ranges)),
                        phase=f"Скачано {done} из {len(ranges)}",
                    )
            downloaded.sort(key=lambda item: item[0])
            note(f"downloaded={len(downloaded)}")

            self._update(job_id, status="analyzing", phase="Ищу блоки", progress=68)
            segments: list[dict[str, Any]] = []
            all_points: list[dict[str, Any]] = []
            for index, start, end, path in downloaded:
                points = self._block_scores(path, start)
                boxes: list[dict[str, Any]] = []
                scores = [point["score"] for point in points] or [0.0]
                segments.append(
                    {
                        "index": index,
                        "start": start,
                        "end": end,
                        "file": path.name,
                        "url": f"/api/reviews/{job_id}/segments/{path.name}",
                        "mean_score": round(statistics.fmean(scores), 4),
                        "max_score": round(max(scores), 4),
                        "points": len(points),
                        "boxes": boxes,
                    }
                )
                all_points.extend(
                    {"time": point["time"], "score": point["score"], "segment": index}
                    for point in points
                )
                self._update(
                    job_id,
                    progress=68 + int(27 * index / len(downloaded)),
                    phase=f"Анализ {index} из {len(downloaded)}",
                )

            findings = group_block_events(
                all_points,
                duration,
                sensitivity=self.sensitivity,
                sample_rate=30.0,
            )
            # Localize only temporal candidates; clean segments do not trigger the
            # expensive spatial scan. These are candidate zones, not confirmations.
            for segment in segments:
                related = [
                    finding for finding in findings
                    if finding["start"] <= segment["end"] and finding["end"] >= segment["start"]
                ]
                if not related:
                    continue
                source_path = next(
                    path for item_index, _, _, path in downloaded if item_index == segment["index"]
                )
                local_boxes = self._boxes_for_segment(source_path)
                active_boxes: list[dict[str, Any]] = []
                for box in local_boxes:
                    overlaps = [
                        finding for finding in related
                        if finding["start"] <= segment["end"] and finding["end"] >= segment["start"]
                    ]
                    if not overlaps:
                        continue
                    start_time = max(segment["start"], min(f["start"] for f in overlaps))
                    end_time = min(segment["end"], max(f["end"] for f in overlaps))
                    segment_duration = max(0.001, segment["end"] - segment["start"])
                    overlap_duration = max(0.0, end_time - start_time)
                    persistence = min(1.0, overlap_duration / segment_duration)
                    segment_scores = [
                        float(item.get("max_score") or 0.0)
                        for item in segments
                    ]
                    baseline = statistics.median(segment_scores) if segment_scores else 1.0
                    box_score = float(box["score"]) if math.isfinite(float(box["score"])) else 0.0
                    texture_contrast = box_score / max(baseline, 0.001)
                    texture_contrast = texture_contrast if math.isfinite(texture_contrast) else 0.0
                    if persistence < 0.20:
                        continue
                    box.update(
                        {
                            "start": round(start_time, 3),
                            "end": round(end_time, 3),
                            "area_ratio": round(box["w"] * box["h"], 6),
                            "persistence": round(persistence, 3),
                            "texture_contrast": round(texture_contrast, 3),
                            "grid": f"{GRID_COLS}x{GRID_ROWS}",
                            "status": "candidate",
                            "type": "blocking",
                        }
                    )
                    active_boxes.append(box)
                segment["boxes"] = active_boxes
            artifact_summary = rule_summary(findings, duration)
            artifact_summary["sensitivity"] = sensitivity_config(self.sensitivity).name
            artifact_summary["localized_candidates"] = sum(
                len(segment.get("boxes") or []) for segment in segments
            )
            timeline = [
                {
                    "index": segment["index"],
                    "start": segment["start"],
                    "end": segment["end"],
                    "score": segment["max_score"],
                }
                for segment in segments
            ]
            self._update(
                job_id,
                status="ready",
                phase="Готово",
                progress=100,
                segments=segments,
                findings=findings,
                artifact_summary=artifact_summary,
                timeline=timeline,
                quality_options=quality_options(downloaded[0][3], self.ffprobe) if downloaded else [],
            )
            # Сгенерировать скриншоты для отчёта
            shots: list[dict[str, Any]] = []
            for segment in segments:
                if not segment.get("boxes"):
                    continue
                source_path = next(
                    path
                    for item_index, _, _, path in downloaded
                    if item_index == segment["index"]
                )
                shots.extend(
                    self._render_segment_shots(job_id, segment, source_path, segment["boxes"])
                )
            if shots:
                self._update(job_id, shots=shots)
            self._write(job_id)
            if self._on_complete:
                try:
                    completed = self.get(job_id)
                    if completed:
                        self._on_complete(completed["candidate_id"], completed)
                except Exception as error:  # noqa: BLE001 - persistence must not fail the job
                    note(f"callback failed: {type(error).__name__}: {error}")
        except BaseException as error:  # noqa: BLE001 - job boundary must surface any failure
            note(f"FAILED {type(error).__name__}: {error}")
            self._update(
                job_id,
                status="failed",
                phase="Ошибка",
                error=f"{type(error).__name__}: {error}",
                progress=100,
            )
            self._write(job_id)
