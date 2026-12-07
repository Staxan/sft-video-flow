from __future__ import annotations

import copy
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

MAX_REVIEW_SECONDS = 300
SEGMENT_SECONDS = 8.0
MAX_SEGMENTS = 12
GRID_COLS = 4
GRID_ROWS = 3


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


class ReviewManager:
    """Build short review playlists and score blockiness with ffmpeg."""

    def __init__(
        self,
        root: Path,
        max_workers: int = 2,
        on_complete: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        self.ffprobe = shutil.which("ffprobe") or "ffprobe"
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
            "timeline": [],
            "max_duration": MAX_REVIEW_SECONDS,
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
            "--socket-timeout",
            "20",
            "--print",
            "%(duration)s",
            url,
        ]
        try:
            result = _run(command, self.root, 60)
            for line in reversed(result.stdout.splitlines()):
                try:
                    value = float(line.strip())
                    if math.isfinite(value) and value > 0:
                        return value
                except ValueError:
                    continue
        except (OSError, subprocess.TimeoutExpired):
            pass
        return fallback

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

    def _download_segment(
        self,
        job_dir: Path,
        url: str,
        index: int,
        start: float,
        end: float,
        timeout: int = 120,
    ) -> Path:
        target = job_dir / "segments" / f"seg_{index:02d}.%(ext)s"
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
            str(target),
            url,
        ]
        result = _run(command, job_dir, timeout)
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "").strip().splitlines()
            raise RuntimeError(message[-1] if message else "не удалось скачать фрагмент")
        files = sorted((job_dir / "segments").glob(f"seg_{index:02d}.*"))
        files = [path for path in files if path.suffix in {".mp4", ".webm", ".mkv"}]
        if not files or files[0].stat().st_size < 4096:
            raise RuntimeError("фрагмент не создан")
        return files[0]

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

    def _cell_score(self, segment: Path, row: int, col: int, source_w: int, source_h: int) -> float:
        """Mean blockdetect score for one grid cell of a segment."""
        if source_w <= 0 or source_h <= 0:
            return 0.0
        cell_w = max(2, (source_w // GRID_COLS) // 2 * 2)
        cell_h = max(2, (source_h // GRID_ROWS) // 2 * 2)
        meta = segment.parent / f"cell_{row}_{col}.txt"
        filter_value = (
            f"crop={cell_w}:{cell_h}:{col * cell_w}:{row * cell_h},"
            "blockdetect=period_min=8:period_max=32:planes=1,"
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

    def _boxes_for_segment(self, segment: Path) -> list[dict[str, float]]:
        source_w, source_h = self._segment_size(segment)
        cells: list[tuple[int, int, float]] = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = {
                pool.submit(self._cell_score, segment, row, col, source_w, source_h): (row, col)
                for row in range(GRID_ROWS)
                for col in range(GRID_COLS)
            }
            for future in as_completed(futures):
                row, col = futures[future]
                cells.append((row, col, future.result()))
        scores = [score for _, _, score in cells]
        if not scores:
            return []
        median = statistics.median(scores)
        threshold = max(1.01, median * 1.06)
        hot = {(row, col, score) for row, col, score in cells if score >= threshold}
        if not hot:
            return []
        # Keep only the strongest cells so the picture does not turn into a grid.
        hot = set(sorted(hot, key=lambda item: item[2], reverse=True)[:8])
        boxes: list[dict[str, float]] = []
        for row in range(GRID_ROWS):
            columns = sorted(col for r, col, _ in hot if r == row)
            if not columns:
                continue
            start = columns[0]
            previous = columns[0]
            for col in columns[1:] + [None]:
                if col is not None and col == previous + 1:
                    previous = col
                    continue
                row_scores = [score for r, c, score in hot if r == row and start <= c <= previous]
                boxes.append(
                    {
                        "x": round(start / GRID_COLS, 4),
                        "y": round(row / GRID_ROWS, 4),
                        "w": round((previous - start + 1) / GRID_COLS, 4),
                        "h": round(1 / GRID_ROWS, 4),
                        "score": round(max(row_scores), 4),
                    }
                )
                if col is not None:
                    start = col
                    previous = col
        boxes.sort(key=lambda item: item["score"], reverse=True)
        return boxes[:5]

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
            fallback = float(candidate.get("duration_ms") or 0) / 1000
            duration = self._duration(candidate["canonical_url"], fallback)
            note(f"duration={duration}")
            if duration <= 0:
                raise RuntimeError("не удалось определить длительность видео")
            if duration > MAX_REVIEW_SECONDS:
                raise RuntimeError(
                    f"Видео длиннее {MAX_REVIEW_SECONDS // 60} минут. "
                    "Для проверки блоков нужен ролик до 5 минут."
                )
            if duration < 5:
                raise RuntimeError("Видео короче 5 секунд")
            ranges = self._plan(duration)
            self._update(job_id, duration=round(duration, 3), progress=4, phase="Скачиваю фрагменты")
            note(f"ranges={len(ranges)}")

            downloaded: list[tuple[int, float, float, Path]] = []
            with ThreadPoolExecutor(max_workers=min(4, len(ranges))) as pool:
                futures = {
                    pool.submit(
                        self._download_segment,
                        job_dir,
                        candidate["canonical_url"],
                        index,
                        start,
                        end,
                    ): (index, start, end)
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
                boxes = self._boxes_for_segment(path)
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

            values = [point["score"] for point in all_points]
            findings: list[dict[str, Any]] = []
            if values:
                median = statistics.median(values)
                threshold = max(_pct(values, 0.95), median * 1.015)
                candidates = [point for point in all_points if point["score"] >= threshold]
                candidates.sort(key=lambda point: point["score"], reverse=True)
                chosen: list[dict[str, Any]] = []
                for point in candidates:
                    if all(abs(point["time"] - other["time"]) >= 1.0 for other in chosen):
                        chosen.append(
                            {
                                "time": point["time"],
                                "score": round(point["score"], 4),
                                "segment": point["segment"],
                                "level": "high" if point["score"] >= _pct(values, 0.99) else "medium",
                            }
                        )
                    if len(chosen) >= 12:
                        break
                findings = sorted(chosen, key=lambda item: item["time"])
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
                timeline=timeline,
            )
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
