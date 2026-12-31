from __future__ import annotations

import os
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .config import AppConfig
from .db import Database, seed_demo
from .downloads import DownloadManager
from .media import MediaQualityManager
from .metadata import fetch_youtube_metadata, split_urls
from .repository import (
    CandidateConflict,
    CandidateNotFound,
    InvalidStage,
    Repository,
)
from .review import ReviewManager
from .urls import InvalidVideoURL, classify_url


class CandidateCreate(BaseModel):
    url: str
    title: str | None = None
    category: str = "Без категории"
    channel_name: str | None = None
    note: str | None = None


class CandidateBulkCreate(BaseModel):
    urls: list[str] | str
    category: str = "Без категории"
    note: str | None = None


class MoveRequest(BaseModel):
    stage: str


class DuplicateRequest(BaseModel):
    status: str


class SettingsUpdate(BaseModel):
    display_name: str | None = None
    project_id: str | None = None
    project_name: str | None = None
    per_channel_limit: int | str | None = None
    theme: str | None = None
    timezone: str | None = None
    automation_mode: str | None = None
    language: str | None = None
    max_review_minutes: int | str | None = None
    artifact_sensitivity: str | None = None
    cache_retention_days: int | str | None = None


class TaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = "Без категории"
    queries: list[str] | str
    languages: list[str] | str = ["ru"]
    target_count: int = Field(default=10, ge=1, le=100)
    per_channel_limit: int = Field(default=10, ge=1, le=100)
    scheduled_at: str | None = None
    timezone: str = "Europe/Moscow"


def create_app(config: AppConfig | dict[str, Any] | None = None) -> FastAPI:
    if config is None:
        cfg = AppConfig.load()
    elif isinstance(config, dict):
        cfg = AppConfig(**config)
    else:
        cfg = config
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.initialize()
    if cfg.demo:
        seed_demo(db)
    repo = Repository(db)
    stored_settings = repo.get_settings()
    try:
        max_review_minutes = max(1, int(stored_settings.get("max_review_minutes", "5")))
    except ValueError:
        max_review_minutes = 5
    sensitivity = stored_settings.get("artifact_sensitivity", os.environ.get("KADR_ARTIFACT_SENSITIVITY", "standard"))
    reviews = ReviewManager(
        cfg.reviews_dir,
        on_complete=repo.save_review,
        sensitivity=sensitivity,
    )
    reviews.max_duration_seconds = max_review_minutes * 60
    downloads = DownloadManager(repo, cfg.media_dir)
    media_quality = MediaQualityManager(cfg.media_dir)

    static_dir = Path(__file__).parent / "web" / "static"
    app = FastAPI(title="КАДР (KADR)", version=__version__)
    app.state.config = cfg
    app.state.db = db
    app.state.repo = repo
    app.state.reviews = reviews
    app.state.downloads = downloads
    app.state.media_quality = media_quality
    app.router.on_shutdown.append(downloads.close)
    app.mount("/assets", StaticFiles(directory=static_dir), name="assets")

    @app.exception_handler(CandidateConflict)
    async def conflict_handler(request: Request, exc: CandidateConflict):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(CandidateNotFound)
    async def not_found_handler(request: Request, exc: CandidateNotFound):
        return JSONResponse(status_code=404, content={"detail": "Кандидат не найден."})

    @app.exception_handler(InvalidStage)
    async def stage_handler(request: Request, exc: InvalidStage):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(InvalidVideoURL)
    async def url_handler(request: Request, exc: InvalidVideoURL):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/", include_in_schema=False)
    async def index():
        return FileResponse(static_dir / "index.html")

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "version": __version__, "data_dir": str(cfg.data_dir)}

    @app.get("/api/candidates")
    async def list_candidates(
        stage: str | None = None,
        q: str = "",
        period: str = "all",
        page: int = 1,
        page_size: int = 50,
    ):
        since = None
        settings = repo.get_settings()
        try:
            zone = ZoneInfo(settings.get("timezone", "Europe/Moscow"))
        except (KeyError, ValueError):
            zone = timezone(timedelta(hours=3))
        now = datetime.now(zone)
        if period == "today":
            since = now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC).isoformat()
        elif period == "week":
            since = (now - timedelta(days=7)).astimezone(UTC).isoformat()
        elif period == "month":
            since = (now - timedelta(days=30)).astimezone(UTC).isoformat()
        result = repo.list_candidates(
            stage=stage,
            query=q,
            since=since,
            page=page,
            page_size=page_size,
        )
        result["counts"] = repo.stats()["counts"]
        return result

    @app.post("/api/candidates/refresh-metadata")
    async def refresh_metadata(limit: int = 100):
        rows = repo.candidates_missing_metadata(limit)
        if not rows:
            return {"updated": 0, "failed": 0, "total": 0}
        with ThreadPoolExecutor(max_workers=min(6, len(rows))) as pool:
            metadata_list = list(pool.map(lambda row: fetch_youtube_metadata(row["url"]), rows))
        updated = 0
        failed = 0
        for row, metadata in zip(rows, metadata_list, strict=True):
            if not metadata.title and not metadata.channel_id and not metadata.duration_ms:
                failed += 1
                continue
            repo.update_metadata(row["id"], metadata)
            updated += 1
        return {"updated": updated, "failed": failed, "total": len(rows)}

    @app.get("/api/candidates/{candidate_id}")
    async def get_candidate(candidate_id: str):
        return repo.get_candidate(candidate_id)

    @app.post("/api/candidates/{candidate_id}/review", status_code=202)
    async def start_review(candidate_id: str):
        candidate = repo.get_candidate(candidate_id)
        return reviews.start(candidate)

    @app.get("/api/reviews/{job_id}")
    async def get_review(job_id: str):
        job = reviews.get(job_id)
        if not job:
            return JSONResponse(status_code=404, content={"detail": "Проверка не найдена."})
        return job

    @app.get("/api/reviews/{job_id}/qualities")
    async def review_qualities(job_id: str):
        job = reviews.get(job_id)
        if not job:
            raise HTTPException(404, "Проверка не найдена.")
        segments = job.get("segments") or []
        if not segments:
            raise HTTPException(409, "Сегменты ещё не готовы.")
        path = reviews.segment_path(job_id, segments[0].get("file", ""))
        if not path:
            raise HTTPException(404, "Фрагмент не найден.")
        return {"items": media_quality.options(path)}

    @app.get("/api/reviews/{job_id}/segments/{filename}")
    async def get_review_segment(job_id: str, filename: str, quality: str = "original"):
        path = reviews.segment_path(job_id, filename)
        if not path:
            raise HTTPException(404, "Фрагмент не найден.")
        try:
            selected = media_quality.resolve(path, quality)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(500, str(error)) from error
        return FileResponse(selected, media_type="video/mp4", filename=selected.name, content_disposition_type="inline")

    @app.get("/api/reviews/{job_id}/report")
    async def get_review_report(job_id: str):
        job = reviews.get(job_id)
        if not job:
            raise HTTPException(404, "Проверка не найдена.")
        return reviews.report(job_id)

    @app.get("/api/reviews/{job_id}/shots/{filename}")
    async def get_review_shot(job_id: str, filename: str):
        path = reviews.shot_path(job_id, filename)
        if not path:
            raise HTTPException(404, "Скриншот не найден.")
        return FileResponse(path, media_type="image/png", filename=path.name, content_disposition_type="inline")

    @app.post("/api/candidates", status_code=201)
    async def create_candidate(payload: CandidateCreate):
        metadata = None
        if cfg.enrich_metadata and (not payload.title or not payload.channel_name):
            metadata = fetch_youtube_metadata(payload.url)
        return repo.create_candidate(
            url=payload.url,
            title=payload.title or (metadata.title if metadata else None),
            category=payload.category,
            channel_name=payload.channel_name or (metadata.channel_name if metadata else None),
            channel_id=metadata.channel_id if metadata else None,
            channel_url=metadata.channel_url if metadata else None,
            duration_ms=metadata.duration_ms if metadata else None,
            width=metadata.width if metadata else None,
            height=metadata.height if metadata else None,
            resolution_label=metadata.resolution_label if metadata else None,
            note=payload.note,
        )

    @app.post("/api/import/classify")
    async def classify_import(payload: CandidateCreate):
        return classify_url(payload.url)

    @app.post("/api/import/upload", status_code=201)
    async def upload_import(request: Request, filename: str = "video"):
        safe_name = Path(filename).name.strip().replace("\x00", "")
        suffix = Path(safe_name).suffix.lower()
        if not safe_name or suffix not in {
            ".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".mpeg", ".mpg"
        }:
            raise HTTPException(415, "Выбери видеофайл поддерживаемого формата.")
        upload_dir = cfg.media_dir / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        candidate_id = "c_" + uuid.uuid4().hex[:12]
        target = upload_dir / f"{candidate_id}{suffix}"
        size = 0
        try:
            with target.open("wb") as stream:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > 4 * 1024 * 1024 * 1024:
                        raise HTTPException(413, "Файл больше допустимого лимита 4 ГБ.")
                    stream.write(chunk)
            if size == 0:
                raise HTTPException(400, "Файл пустой.")
            return repo.create_local_candidate(str(target), safe_name)
        except Exception:
            target.unlink(missing_ok=True)
            raise

    @app.post("/api/candidates/{candidate_id}/download", status_code=202)
    async def start_download(candidate_id: str):
        try:
            return downloads.start(candidate_id)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/api/candidates/{candidate_id}/media/qualities")
    async def candidate_media_qualities(candidate_id: str):
        item = repo.get_candidate(candidate_id)
        path = item.get("file_path")
        if not path or not Path(path).is_file():
            raise HTTPException(404, "Локальный видеофайл не найден.")
        try:
            return {"items": media_quality.options(Path(path))}
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            raise HTTPException(422, f"Не удалось прочитать параметры видео: {error}") from error

    @app.get("/api/candidates/{candidate_id}/media")
    async def candidate_media(candidate_id: str, quality: str = "original"):
        item = repo.get_candidate(candidate_id)
        raw_path = item.get("file_path")
        if not raw_path or not Path(raw_path).is_file():
            raise HTTPException(404, "Локальный файл не найден.")
        try:
            path = media_quality.resolve(Path(raw_path), quality)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(422, str(error)) from error
        except RuntimeError as error:
            raise HTTPException(500, str(error)) from error
        filename = path.name if quality != "original" else item.get("filename") or path.name
        return FileResponse(
            path,
            filename=filename,
            content_disposition_type="inline",
        )

    @app.post("/api/candidates/bulk", status_code=201)
    async def create_candidates_bulk(payload: CandidateBulkCreate):
        raw = "\n".join(payload.urls) if isinstance(payload.urls, list) else payload.urls
        urls = split_urls(raw)
        if not urls:
            return {"created": [], "duplicates": [], "invalid": [], "total": 0}

        if cfg.enrich_metadata:
            with ThreadPoolExecutor(max_workers=min(8, len(urls))) as pool:
                metadata_list = list(pool.map(fetch_youtube_metadata, urls))
        else:
            metadata_list = [None] * len(urls)

        created: list[dict[str, Any]] = []
        duplicates: list[str] = []
        invalid: list[dict[str, str]] = []
        for url, metadata in zip(urls, metadata_list, strict=True):
            try:
                created.append(
                    repo.create_candidate(
                        url=url,
                        title=metadata.title if metadata else None,
                        category=payload.category,
                        channel_name=metadata.channel_name if metadata else None,
                        channel_id=metadata.channel_id if metadata else None,
                        channel_url=metadata.channel_url if metadata else None,
                        duration_ms=metadata.duration_ms if metadata else None,
                        width=metadata.width if metadata else None,
                        height=metadata.height if metadata else None,
                        resolution_label=metadata.resolution_label if metadata else None,
                        note=payload.note,
                    )
                )
            except CandidateConflict:
                duplicates.append(url)
            except (InvalidVideoURL, ValueError) as error:
                invalid.append({"url": url, "reason": str(error)})
        return {
            "created": created,
            "duplicates": duplicates,
            "invalid": invalid,
            "total": len(urls),
        }

    @app.post("/api/candidates/{candidate_id}/move")
    async def move_candidate(candidate_id: str, payload: MoveRequest):
        return repo.move_candidate(candidate_id, payload.stage)

    @app.post("/api/candidates/{candidate_id}/duplicate")
    async def set_duplicate(candidate_id: str, payload: DuplicateRequest):
        return repo.set_duplicate(candidate_id, payload.status)

    @app.delete("/api/candidates/{candidate_id}", status_code=204)
    async def delete_candidate(candidate_id: str):
        repo.delete_candidate(candidate_id)

    @app.get("/api/stats")
    async def stats():
        return repo.stats()

    @app.get("/api/settings")
    async def get_settings():
        return repo.get_settings()

    @app.put("/api/settings")
    async def update_settings(payload: SettingsUpdate):
        values = {key: value for key, value in payload.model_dump().items() if value is not None}
        result = repo.update_settings(values)
        try:
            reviews.max_duration_seconds = max(1, int(result.get("max_review_minutes", "5"))) * 60
        except ValueError:
            reviews.max_duration_seconds = 5 * 60
        reviews.sensitivity = result.get("artifact_sensitivity", "standard")
        return result

    @app.get("/api/tasks")
    async def list_tasks():
        return {"items": repo.list_tasks()}

    @app.post("/api/tasks", status_code=201)
    async def create_task(payload: TaskCreate):
        return repo.create_task(payload.model_dump())

    @app.delete("/api/tasks/{task_id}", status_code=204)
    async def delete_task(task_id: str):
        repo.delete_task(task_id)

    return app


app = create_app()