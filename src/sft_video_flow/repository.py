from __future__ import annotations

import json
import math
import sqlite3
import uuid
from datetime import datetime
from typing import Any

from .db import Database, audit, utc_now
from .urls import normalize_video_url


def _finite_value(value: Any, fallback: float = 0.0) -> Any:
    """Replace non-finite floats (inf, NaN) with a JSON-safe fallback."""
    if isinstance(value, float) and not math.isfinite(value):
        return fallback
    if isinstance(value, int):
        return value
    if isinstance(value, list):
        return [_finite_value(item, fallback) for item in value]
    if isinstance(value, dict):
        return {key: _finite_value(item, fallback) for key, item in value.items()}
    return value


class CandidateConflict(ValueError):
    pass


class CandidateNotFound(KeyError):
    pass


class InvalidStage(ValueError):
    pass


STAGES = {"new", "done", "rejected"}
STAGE_LABELS = {"new": "Новые", "done": "Готово", "rejected": "Отклонено"}
ALLOWED_TRANSITIONS = {
    ("new", "done"),
    ("new", "rejected"),
    ("done", "new"),
    ("done", "rejected"),
    ("rejected", "new"),
}


def duration_label(ms: int | None) -> str:
    if not ms:
        return "0:00"
    total = ms // 1000
    minutes, seconds = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


def _format_timecode(seconds: Any) -> str:
    try:
        total = int(float(seconds or 0))
    except (TypeError, ValueError):
        total = 0
    minutes, secs = divmod(max(0, total), 60)
    return f"{minutes:02d}:{secs:02d}"


def _decode_list(value: str | None) -> list[Any]:
    if not value:
        return []
    try:
        data = json.loads(value)
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def row_to_candidate(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["flags"] = _decode_list(data.pop("flags_json", "[]"))
    data["checks"] = _decode_list(data.pop("checks_json", "[]"))
    report = data.pop("report_json", None)
    data["report"] = json.loads(report) if report else None
    data["duration"] = duration_label(data.get("duration_ms"))
    return data


class Repository:
    def __init__(self, db: Database):
        self.db = db

    # Candidates ---------------------------------------------------------
    def create_local_candidate(self, file_path: str, filename: str) -> dict[str, Any]:
        now = utc_now()
        candidate_id = "c_" + uuid.uuid4().hex[:12]
        local_url = f"local://{candidate_id}"
        with self.db.connect() as conn:
            conn.execute(
                """INSERT INTO candidates(
                   id, canonical_url, provider, provider_video_id, title, category,
                   stage, duplicate_status, analysis_status, flags_json, checks_json,
                   source_type, file_path, filename, download_status,
                   created_at, updated_at, stage_changed_at
                ) VALUES (?, ?, 'local', ?, ?, 'Без категории', 'new', 'unchecked',
                   'not_started', '[]', ?, 'local_upload', ?, ?, 'downloaded', ?, ?, ?)""",
                (candidate_id, local_url, candidate_id, filename, '["Локальный файл"]',
                 file_path, filename, now, now, now),
            )
            audit(conn, "candidate", candidate_id, "local_file_uploaded", {"filename": filename})
            return row_to_candidate(conn.execute(
                "SELECT * FROM candidates WHERE id = ?", (candidate_id,)
            ).fetchone())

    def list_candidates(
        self,
        stage: str | None = None,
        query: str = "",
        since: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict[str, Any]:
        where = []
        params: list[Any] = []
        if stage:
            if stage not in STAGES:
                raise InvalidStage("Неизвестный этап.")
            where.append("stage = ?")
            params.append(stage)
        if query.strip():
            where.append("(title LIKE ? OR channel_name LIKE ? OR canonical_url LIKE ?)")
            needle = f"%{query.strip()}%"
            params.extend([needle, needle, needle])
        if since:
            date_column = "created_at" if stage in {None, "new"} else "COALESCE(stage_changed_at, updated_at, created_at)"
            where.append(f"{date_column} >= ?")
            params.append(since)
        where_sql = (" WHERE " + " AND ".join(where)) if where else ""
        size = max(1, min(50, int(page_size or 50)))
        with self.db.connect() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) AS n FROM candidates{where_sql}", params
            ).fetchone()["n"]
            pages = max(1, (total + size - 1) // size)
            current = max(1, min(int(page or 1), pages))
            order_column = "created_at" if stage in {None, "new"} else "COALESCE(stage_changed_at, updated_at, created_at)"
            rows = conn.execute(
                f"SELECT * FROM candidates{where_sql} ORDER BY {order_column} DESC, rowid DESC LIMIT ? OFFSET ?",
                [*params, size, (current - 1) * size],
            ).fetchall()
            return {
                "items": [row_to_candidate(row) for row in rows],
                "total": total,
                "page": current,
                "pages": pages,
                "page_size": size,
            }

    def get_candidate(self, candidate_id: str) -> dict[str, Any]:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if not row:
                raise CandidateNotFound(candidate_id)
            return row_to_candidate(row)

    def candidates_missing_metadata(self, limit: int = 100) -> list[dict[str, str]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """SELECT id, canonical_url FROM candidates
                   WHERE resolution_label IS NULL OR channel_id IS NULL OR duration_ms IS NULL
                   ORDER BY created_at DESC LIMIT ?""",
                (max(1, min(500, limit)),),
            ).fetchall()
            return [{"id": row["id"], "url": row["canonical_url"]} for row in rows]

    def update_download(
        self,
        candidate_id: str,
        *,
        status: str,
        progress: float | None = None,
        file_path: str | None = None,
        filename: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        if status not in {"queued", "downloading", "downloaded", "failed"}:
            raise ValueError("Неизвестный статус скачивания.")
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if not row:
                raise CandidateNotFound(candidate_id)
            conn.execute(
                """UPDATE candidates SET download_status = ?, download_progress = ?,
                   file_path = COALESCE(?, file_path), filename = COALESCE(?, filename),
                   download_error = ?, source_type = CASE WHEN ? = 'downloaded' THEN 'download' ELSE source_type END,
                   updated_at = ? WHERE id = ?""",
                (status, progress, file_path, filename, error, status, utc_now(), candidate_id),
            )
            updated = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            return row_to_candidate(updated)

    def update_metadata(self, candidate_id: str, metadata: Any) -> dict[str, Any]:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if not row:
                raise CandidateNotFound(candidate_id)
            now = utc_now()
            conn.execute(
                """UPDATE candidates SET
                   title = COALESCE(?, title),
                   channel_name = COALESCE(?, channel_name),
                   channel_id = COALESCE(?, channel_id),
                   channel_url = COALESCE(?, channel_url),
                   duration_ms = COALESCE(?, duration_ms),
                   width = COALESCE(?, width),
                   height = COALESCE(?, height),
                   resolution_label = COALESCE(?, resolution_label),
                   updated_at = ?
                   WHERE id = ?""",
                (
                    metadata.title,
                    metadata.channel_name,
                    metadata.channel_id,
                    metadata.channel_url,
                    metadata.duration_ms,
                    metadata.width,
                    metadata.height,
                    metadata.resolution_label,
                    now,
                    candidate_id,
                ),
            )
            updated = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            return row_to_candidate(updated)

    def save_review(self, candidate_id: str, job: dict[str, Any]) -> None:
        findings = job.get("findings") or []
        report = {
            "findings": [
                {
                    "title": "Подозрительная зона",
                    "time": _format_timecode(item.get("time")),
                    "text": f"blockdetect score {item.get('score')}",
                    "score": item.get("score"),
                    "segment": item.get("segment"),
                }
                for item in findings
            ],
            "segments": job.get("segments") or [],
            "duration": job.get("duration"),
            "reviewed_at": utc_now(),
        }
        # Сериализация JSON не принимает inf/NaN - страхуем рекурсивно.
        report = _finite_value(report)
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE candidates SET analysis_status = 'done', report_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(report, ensure_ascii=False), utc_now(), candidate_id),
            )
            audit(conn, "candidate", candidate_id, "review_completed", {"findings": len(findings)})

    def create_candidate(
        self,
        url: str,
        title: str | None = None,
        category: str = "Без категории",
        channel_name: str | None = None,
        channel_id: str | None = None,
        channel_url: str | None = None,
        note: str | None = None,
        duration_ms: int | None = None,
        width: int | None = None,
        height: int | None = None,
        resolution_label: str | None = None,
    ) -> dict[str, Any]:
        normalized = normalize_video_url(url)
        now = utc_now()
        candidate_id = "c_" + uuid.uuid4().hex[:12]
        title_value = (title or "").strip() or f"YouTube {normalized.video_id}"
        checks = ["Ссылка очищена"]
        flags: list[str] = []
        with self.db.connect() as conn:
            exists = conn.execute(
                "SELECT stage, stage_changed_at, created_at FROM candidates WHERE canonical_url = ?",
                (normalized.url,),
            ).fetchone()
            if exists:
                stage_label = STAGE_LABELS.get(exists["stage"], exists["stage"])
                moved_raw = exists["stage_changed_at"] or exists["created_at"] or ""
                try:
                    moved = datetime.fromisoformat(moved_raw).strftime("%d.%m.%Y")
                except ValueError:
                    moved = moved_raw[:10]
                raise CandidateConflict(f"Уже в базе: {stage_label}, {moved}.")
            conn.execute(
                """INSERT INTO candidates(
                   id, canonical_url, provider, provider_video_id, title,
                   channel_id, channel_name, channel_url, thumbnail_url, category, stage,
                   duration_ms, width, height, resolution_label,
                   duplicate_status, analysis_status, flags_json, checks_json,
                   note, created_at, updated_at, stage_changed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?, ?, ?, ?, 'unchecked', 'not_started', ?, ?, ?, ?, ?, ?)""",
                (
                    candidate_id,
                    normalized.url,
                    normalized.provider,
                    normalized.video_id,
                    title_value,
                    channel_id,
                    channel_name or "Не указан",
                    channel_url,
                    normalized.thumbnail_url,
                    category.strip() or "Без категории",
                    duration_ms,
                    width,
                    height,
                    resolution_label,
                    json.dumps(flags, ensure_ascii=False),
                    json.dumps(checks, ensure_ascii=False),
                    note,
                    now,
                    now,
                    now,
                ),
            )
            audit(conn, "candidate", candidate_id, "created", {"url": normalized.url})
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            return row_to_candidate(row)

    def move_candidate(self, candidate_id: str, target: str) -> dict[str, Any]:
        if target not in STAGES:
            raise InvalidStage("Неизвестный этап.")
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if not row:
                raise CandidateNotFound(candidate_id)
            current = row["stage"]
            if (current, target) not in ALLOWED_TRANSITIONS:
                raise InvalidStage(f"Переход {current} -> {target} запрещён.")
            now = utc_now()
            date_done = datetime.now().strftime("%d.%m.%Y") if target == "done" else row["date_done"]
            conn.execute(
                "UPDATE candidates SET stage = ?, date_done = ?, stage_changed_at = ?, updated_at = ? WHERE id = ?",
                (target, date_done, now, now, candidate_id),
            )
            audit(conn, "candidate", candidate_id, "stage_changed", {"from": current, "to": target})
            updated = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            return row_to_candidate(updated)

    def set_duplicate(self, candidate_id: str, status: str) -> dict[str, Any]:
        if status not in {"unchecked", "new", "duplicate"}:
            raise InvalidStage("Неизвестный статус анти-дубля.")
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if not row:
                raise CandidateNotFound(candidate_id)
            now = utc_now()
            conn.execute(
                "UPDATE candidates SET duplicate_status = ?, duplicate_checked_at = ?, updated_at = ? WHERE id = ?",
                (status, now if status != "unchecked" else None, now, candidate_id),
            )
            if status == "duplicate":
                conn.execute(
                    "UPDATE candidates SET stage = 'rejected', stage_changed_at = ?, note = ?, updated_at = ? WHERE id = ?",
                    (now, "Ссылка уже есть в базе анти-дубля.", now, candidate_id),
                )
            audit(conn, "candidate", candidate_id, "duplicate_status", {"status": status})
            updated = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            return row_to_candidate(updated)

    def delete_candidate(self, candidate_id: str) -> None:
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM candidates WHERE id = ?", (candidate_id,))
            if cur.rowcount == 0:
                raise CandidateNotFound(candidate_id)
            audit(conn, "candidate", candidate_id, "deleted")

    def stats(self) -> dict[str, Any]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT stage, COUNT(*) AS n FROM candidates GROUP BY stage").fetchall()
            data = {stage: 0 for stage in STAGES}
            data.update({row["stage"]: row["n"] for row in rows})
            total = sum(data.values())
            channel_rows = conn.execute(
                "SELECT channel_id, COUNT(*) AS n FROM candidates WHERE channel_id IS NOT NULL GROUP BY channel_id"
            ).fetchall()
            return {
                "counts": data,
                "total": total,
                "channels": {row["channel_id"]: row["n"] for row in channel_rows},
            }

    # Settings -----------------------------------------------------------
    def get_settings(self) -> dict[str, str]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {row["key"]: row["value"] for row in rows}

    def update_settings(self, values: dict[str, Any]) -> dict[str, str]:
        allowed = {
            "display_name",
            "project_id",
            "project_name",
            "per_channel_limit",
            "theme",
            "timezone",
            "automation_mode",
            "language",
            "max_review_minutes",
            "artifact_sensitivity",
            "cache_retention_days",
        }
        with self.db.connect() as conn:
            for key, value in values.items():
                if key not in allowed:
                    continue
                conn.execute(
                    "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (key, str(value)),
                )
            audit(conn, "settings", "global", "updated", {"keys": sorted(values)})
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {row["key"]: row["value"] for row in rows}

    # Tasks --------------------------------------------------------------
    def list_tasks(self) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM tasks ORDER BY created_at DESC").fetchall()
            result = []
            for row in rows:
                item = dict(row)
                item["queries"] = _decode_list(item.pop("queries_json", "[]"))
                item["languages"] = _decode_list(item.pop("languages_json", "[]"))
                result.append(item)
            return result

    def create_task(self, payload: dict[str, Any]) -> dict[str, Any]:
        task_id = "t_" + uuid.uuid4().hex[:12]
        now = utc_now()
        queries = payload.get("queries") or []
        languages = payload.get("languages") or ["ru"]
        if isinstance(queries, str):
            queries = [q.strip() for q in queries.split(",") if q.strip()]
        if isinstance(languages, str):
            languages = [x.strip() for x in languages.split(",") if x.strip()]
        if not queries:
            raise ValueError("Добавьте хотя бы один ключевой запрос.")
        with self.db.connect() as conn:
            conn.execute(
                """INSERT INTO tasks(
                  id, name, category, queries_json, languages_json, target_count,
                  per_channel_limit, scheduled_at, timezone, status,
                  progress_current, progress_total, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', 0, ?, ?, ?)""",
                (
                    task_id,
                    payload.get("name") or "Новая задача",
                    payload.get("category") or "Без категории",
                    json.dumps(queries, ensure_ascii=False),
                    json.dumps(languages, ensure_ascii=False),
                    int(payload.get("target_count") or 10),
                    int(payload.get("per_channel_limit") or 10),
                    payload.get("scheduled_at"),
                    payload.get("timezone") or "Europe/Moscow",
                    int(payload.get("target_count") or 10),
                    now,
                    now,
                ),
            )
            audit(conn, "task", task_id, "created", {"name": payload.get("name")})
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            item = dict(row)
            item["queries"] = _decode_list(item.pop("queries_json", "[]"))
            item["languages"] = _decode_list(item.pop("languages_json", "[]"))
            return item

    def delete_task(self, task_id: str) -> None:
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            if cur.rowcount == 0:
                raise CandidateNotFound(task_id)