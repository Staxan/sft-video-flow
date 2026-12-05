from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime
from typing import Any

from .db import Database, audit, utc_now
from .urls import normalize_video_url


class CandidateConflict(ValueError):
    pass


class CandidateNotFound(KeyError):
    pass


class InvalidStage(ValueError):
    pass


STAGES = {"new", "anti", "verify", "done", "rejected"}
ALLOWED_TRANSITIONS = {
    ("new", "anti"),
    ("new", "rejected"),
    ("anti", "verify"),
    ("anti", "rejected"),
    ("anti", "new"),
    ("verify", "ready"),
    ("verify", "done"),
    ("verify", "rejected"),
    ("done", "verify"),
    ("rejected", "new"),
}


def duration_label(ms: int | None) -> str:
    if not ms:
        return "0:00"
    total = ms // 1000
    minutes, seconds = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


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
    def list_candidates(self, stage: str | None = None, query: str = "") -> list[dict[str, Any]]:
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
        sql = "SELECT * FROM candidates"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY created_at DESC, rowid DESC"
        with self.db.connect() as conn:
            return [row_to_candidate(row) for row in conn.execute(sql, params).fetchall()]

    def get_candidate(self, candidate_id: str) -> dict[str, Any]:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,)).fetchone()
            if not row:
                raise CandidateNotFound(candidate_id)
            return row_to_candidate(row)

    def create_candidate(
        self,
        url: str,
        title: str | None = None,
        category: str = "Без категории",
        channel_name: str | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        normalized = normalize_video_url(url)
        now = utc_now()
        candidate_id = "c_" + uuid.uuid4().hex[:12]
        title_value = (title or "").strip() or f"YouTube {normalized.video_id}"
        checks = ["Ссылка очищена"]
        flags: list[str] = []
        with self.db.connect() as conn:
            exists = conn.execute(
                "SELECT id FROM candidates WHERE canonical_url = ?",
                (normalized.url,),
            ).fetchone()
            if exists:
                raise CandidateConflict("Эта ссылка уже есть в очереди.")
            conn.execute(
                """INSERT INTO candidates(
                   id, canonical_url, provider, provider_video_id, title,
                   channel_id, channel_name, thumbnail_url, category, stage,
                   duplicate_status, analysis_status, flags_json, checks_json,
                   note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', 'unchecked', 'not_started', ?, ?, ?, ?, ?)""",
                (
                    candidate_id,
                    normalized.url,
                    normalized.provider,
                    normalized.video_id,
                    title_value,
                    None,
                    channel_name or "Не указан",
                    normalized.thumbnail_url,
                    category.strip() or "Без категории",
                    json.dumps(flags, ensure_ascii=False),
                    json.dumps(checks, ensure_ascii=False),
                    note,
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
            if (current, target) not in ALLOWED_TRANSITIONS and not (current == "verify" and target == "done"):
                raise InvalidStage(f"Переход {current} -> {target} запрещён.")
            if target == "verify" and row["duplicate_status"] != "new":
                raise InvalidStage("Сначала отметьте результат анти-дубля как «Новое».")
            now = utc_now()
            date_done = datetime.now().strftime("%d.%m.%Y") if target == "done" else row["date_done"]
            conn.execute(
                "UPDATE candidates SET stage = ?, date_done = ?, updated_at = ? WHERE id = ?",
                (target, date_done, now, candidate_id),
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
                    "UPDATE candidates SET stage = 'rejected', note = ?, updated_at = ? WHERE id = ?",
                    ("Ссылка уже есть в базе анти-дубля.", now, candidate_id),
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