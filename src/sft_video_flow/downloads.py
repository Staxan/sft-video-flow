from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from .repository import Repository
from .urls import InvalidVideoURL, classify_url


class DownloadManager:
    """Run one-off media downloads without blocking the API request."""

    def __init__(self, repo: Repository, media_dir: Path, max_workers: int = 2):
        self.repo = repo
        self.media_dir = Path(media_dir) / "downloads"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="kadr-download")
        self._lock = threading.Lock()
        self._active: set[str] = set()

    def start(self, candidate_id: str) -> dict[str, Any]:
        item = self.repo.get_candidate(candidate_id)
        if item.get("source_type") == "local_upload":
            raise ValueError("Локальный файл уже скачан.")
        try:
            classification = classify_url(item.get("original_url") or item["canonical_url"])
        except InvalidVideoURL as error:
            raise ValueError(str(error)) from error
        if classification["kind"] not in {"platform", "direct_url"}:
            raise ValueError("Этот тип ссылки нельзя скачать.")
        with self._lock:
            if candidate_id in self._active or item.get("download_status") in {"queued", "downloading"}:
                return item
            self.repo.update_download(candidate_id, status="queued", progress=0, error=None)
            self._active.add(candidate_id)
            self._executor.submit(self._run, candidate_id, item["canonical_url"])
        return self.repo.get_candidate(candidate_id)

    def _run(self, candidate_id: str, url: str) -> None:
        try:
            target_dir = self.media_dir / candidate_id
            target_dir.mkdir(parents=True, exist_ok=True)
            output = target_dir / f"{uuid.uuid4().hex}.%(ext)s"
            self.repo.update_download(candidate_id, status="downloading", progress=1, error=None)

            def report_progress(data: dict[str, Any]) -> None:
                if data.get("status") != "downloading":
                    return
                total = data.get("total_bytes") or data.get("total_bytes_estimate")
                downloaded = data.get("downloaded_bytes") or 0
                progress = min(99, max(1, round(downloaded * 100 / total))) if total else None
                self.repo.update_download(candidate_id, status="downloading", progress=progress, error=None)

            is_youtube = False
            try:
                is_youtube = classify_url(url)["provider"] == "youtube"
            except ValueError:
                pass

            options: dict[str, Any] = {
                "format": "bv*+ba/b/bv+wa/best",
                "outtmpl": str(output),
                "noplaylist": True,
                "max_filesize": 4 * 1024 * 1024 * 1024,
                "merge_output_format": "mp4",
                "quiet": True,
                "no_warnings": True,
                "overwrites": False,
                "progress_hooks": [report_progress],
                "socket_timeout": 20,
                "retries": 3,
                "fragment_retries": 10,
            }
            if is_youtube:
                # Решение n-challenge YouTube: cookies из Chrome + JS-runtime (EJS).
                options.update(
                    {
                        "cookiesfrombrowser": ("chrome",),
                        "js_runtimes": {"node": {"cmd": "node"}},
                        "remote_components": ["ejs:github"],
                    }
                )
            with YoutubeDL(options) as downloader:
                info = downloader.extract_info(url, download=True)
                filename = Path(downloader.prepare_filename(info))
            candidates = [filename]
            if filename.suffix.lower() != ".mp4":
                candidates.append(filename.with_suffix(".mp4"))
            candidates.extend(path for path in target_dir.glob("*") if path not in candidates)
            media = next((path for path in candidates if path.is_file() and path.stat().st_size), None)
            if media is None or target_dir.resolve() not in media.resolve().parents:
                raise RuntimeError("yt-dlp не создал локальный видеофайл.")
            self.repo.update_download(
                candidate_id,
                status="downloaded",
                progress=100,
                file_path=str(media.resolve()),
                filename=media.name,
                error=None,
            )
        except (DownloadError, OSError, RuntimeError, ValueError) as error:
            self.repo.update_download(candidate_id, status="failed", progress=0, error=str(error)[:1000])
        finally:
            with self._lock:
                self._active.discard(candidate_id)

    def close(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
