from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS candidates (
  id TEXT PRIMARY KEY,
  canonical_url TEXT NOT NULL UNIQUE,
  provider TEXT NOT NULL,
  provider_video_id TEXT,
  title TEXT NOT NULL,
  channel_id TEXT,
  channel_name TEXT,
  channel_url TEXT,
  duration_ms INTEGER,
  width INTEGER,
  height INTEGER,
  resolution_label TEXT,
  thumbnail_url TEXT,
  category TEXT NOT NULL DEFAULT 'Без категории',
  language TEXT,
  stage TEXT NOT NULL DEFAULT 'new',
  duplicate_status TEXT NOT NULL DEFAULT 'unchecked',
  duplicate_checked_at TEXT,
  manual_decision TEXT,
  analysis_status TEXT NOT NULL DEFAULT 'not_started',
  report_json TEXT,
  flags_json TEXT NOT NULL DEFAULT '[]',
  checks_json TEXT NOT NULL DEFAULT '[]',
  note TEXT,
  source_task_id TEXT,
  source_type TEXT NOT NULL DEFAULT 'platform',
  original_url TEXT,
  file_path TEXT,
  filename TEXT,
  download_status TEXT,
  download_progress REAL,
  download_error TEXT,
  date_done TEXT,
  stage_changed_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_candidates_stage ON candidates(stage);
CREATE INDEX IF NOT EXISTS idx_candidates_channel ON candidates(channel_id);
CREATE INDEX IF NOT EXISTS idx_candidates_created ON candidates(created_at DESC);

CREATE TABLE IF NOT EXISTS artifacts (
  id TEXT PRIMARY KEY,
  candidate_id TEXT NOT NULL REFERENCES candidates(id) ON DELETE CASCADE,
  code TEXT NOT NULL,
  severity TEXT NOT NULL,
  start_ms INTEGER,
  end_ms INTEGER,
  bbox_json TEXT,
  confidence REAL,
  explanation TEXT NOT NULL,
  evidence_path TEXT,
  user_verdict TEXT NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS tasks (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  queries_json TEXT NOT NULL,
  languages_json TEXT NOT NULL,
  target_count INTEGER NOT NULL,
  per_channel_limit INTEGER NOT NULL DEFAULT 10,
  scheduled_at TEXT,
  timezone TEXT NOT NULL DEFAULT 'Europe/Moscow',
  status TEXT NOT NULL DEFAULT 'draft',
  progress_current INTEGER NOT NULL DEFAULT 0,
  progress_total INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  lease_owner TEXT,
  lease_expires_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  payload_json TEXT,
  created_at TEXT NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "display_name": "Андрей",
    "project_id": "86_87",
    "project_name": "SFT YouTube + Vimeo",
    "per_channel_limit": "10",
    "theme": "system",
    "timezone": "Europe/Moscow",
    "automation_mode": "assisted",
    "language": "ru",
    "max_review_minutes": "5",
    "artifact_sensitivity": "standard",
    "cache_retention_days": "30",
}


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA journal_mode=WAL")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(candidates)").fetchall()
            }
            if "channel_url" not in columns:
                conn.execute("ALTER TABLE candidates ADD COLUMN channel_url TEXT")
            if "stage_changed_at" not in columns:
                conn.execute("ALTER TABLE candidates ADD COLUMN stage_changed_at TEXT")
                conn.execute(
                    "UPDATE candidates SET stage_changed_at = COALESCE(date_done, updated_at, created_at)"
                )
            for column, definition in {
                "source_type": "TEXT NOT NULL DEFAULT 'platform'",
                "original_url": "TEXT",
                "file_path": "TEXT",
                "filename": "TEXT",
                "download_status": "TEXT",
                "download_progress": "REAL",
                "download_error": "TEXT",
            }.items():
                if column not in columns:
                    conn.execute(f"ALTER TABLE candidates ADD COLUMN {column} {definition}")
            # The separate anti-duplicate and manual-review tabs were removed.
            conn.execute("UPDATE candidates SET stage = 'new' WHERE stage = 'anti'")
            conn.execute("UPDATE candidates SET stage = 'done' WHERE stage = 'verify'")
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_candidates_stage_changed ON candidates(stage_changed_at DESC)"
            )
            for key, value in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                    (key, value),
                )

    def count_candidates(self) -> int:
        with self.connect() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0])


def audit(
    conn: sqlite3.Connection,
    entity_type: str,
    entity_id: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        "INSERT INTO audit_events(entity_type, entity_id, event_type, payload_json, created_at) VALUES (?, ?, ?, ?, ?)",
        (entity_type, entity_id, event_type, json.dumps(payload or {}, ensure_ascii=False), utc_now()),
    )


DEMO_CANDIDATES = [
    {
        "url": "https://www.youtube.com/watch?v=A7kBN0rs1SI",
        "title": "4K HDR Realtime River - Real-Time Forest River Ambience",
        "channel_id": "natureambience",
        "channel_name": "Nature Ambience",
        "duration_ms": 66000,
        "resolution_label": "4K",
        "category": "Природа",
        "stage": "new",
        "flags": ["Звук воды", "Без ВМ"],
        "checks": ["Нет наложенного текста", "Звук воды различим", "Разрешение 2160p"],
        "note": "Проверить блочность на воде и камнях в 00:18 и 00:44.",
    },
    {
        "url": "https://www.youtube.com/watch?v=CQZAh1zk2fM",
        "title": "Diving with a Sea Turtle | Great Barrier Reef in 4K",
        "channel_id": "bluewild",
        "channel_name": "Blue Wild",
        "duration_ms": 138000,
        "resolution_label": "4K",
        "category": "Морские животные",
        "stage": "new",
        "flags": ["Приоритет", "Без титров"],
        "checks": ["Источник звука виден", "Нет титров", "Чистый кадр"],
        "note": "Проверить воду на постеризацию.",
    },
    {
        "url": "https://www.youtube.com/watch?v=iufp922grtQ",
        "title": "Giant Sea Turtle Underwater 4K UHD Screensaver",
        "channel_id": "bluewild",
        "channel_name": "Blue Wild",
        "duration_ms": 72000,
        "resolution_label": "4K",
        "category": "Морские животные",
        "stage": "new",
        "flags": ["Без ВМ", "Звук воды"],
        "checks": ["Разрешение проверено", "Целевой звук", "Без интерфейса"],
        "note": "Проверить тёмные участки и воду.",
    },
    {
        "url": "https://www.youtube.com/watch?v=WnkV1Ly1HeM",
        "title": "4K HDR Autumn Waterfall - Stream Sounds",
        "channel_id": "quietterrain",
        "channel_name": "Quiet Terrain",
        "duration_ms": 192000,
        "resolution_label": "4K",
        "category": "Природа",
        "stage": "new",
        "flags": ["Звук воды", "Без текста"],
        "checks": ["Нет плашек", "Звук живой", "Разрешение 2160p"],
        "note": "Высокий риск блочности на однотонной воде.",
    },
    {
        "url": "https://www.youtube.com/watch?v=xsKMXoW_5fA",
        "title": "Forest river ambience - natural water sound",
        "channel_id": "quietterrain",
        "channel_name": "Quiet Terrain",
        "duration_ms": 134000,
        "resolution_label": "4K",
        "category": "Природа",
        "stage": "anti",
        "duplicate_status": "unchecked",
        "flags": ["Новое", "4K"],
        "checks": ["Ссылка очищена", "Канал не повторяется"],
        "note": "Скопировать ссылку и проверить в анти-дубле.",
    },
    {
        "url": "https://www.youtube.com/watch?v=-ge-3EO7hZ8",
        "title": "4k UHD Fairy Glen Wales. Mountain River, Calm Water Sounds",
        "channel_id": "wildcurrent",
        "channel_name": "Wild Current",
        "duration_ms": 261000,
        "resolution_label": "4K",
        "category": "Природа",
        "stage": "anti",
        "duplicate_status": "unchecked",
        "flags": ["Новое", "Звук воды"],
        "checks": ["Ссылка очищена", "Титров нет"],
        "note": "Проверить на дубль.",
    },
    {
        "url": "https://www.youtube.com/watch?v=oTwud3T8L54",
        "title": "O cachorrinho da Marina! | Zig e Sharko",
        "channel_id": "zigeSharko",
        "channel_name": "Zig & Sharko",
        "duration_ms": 1275000,
        "resolution_label": "1080p",
        "category": "Анимация",
        "stage": "rejected",
        "duplicate_status": "new",
        "flags": ["Отклонено", "НР"],
        "checks": ["Длительность", "Анимация"],
        "note": "Полнометражный мультфильм, не отдельный SFT-фрагмент.",
    },
]


def seed_demo(db: Database) -> int:
    """Insert a small, clearly marked demo set once."""
    if db.count_candidates() > 0:
        return 0
    now = utc_now()
    inserted = 0
    with db.connect() as conn:
        for item in DEMO_CANDIDATES:
            url = item["url"]
            video_id = url.split("v=", 1)[-1]
            thumb = f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg"
            candidate_id = "c_" + uuid.uuid4().hex[:12]
            conn.execute(
                """INSERT INTO candidates(
                  id, canonical_url, provider, provider_video_id, title, channel_id,
                  channel_name, duration_ms, resolution_label, thumbnail_url, category,
                  stage, duplicate_status, manual_decision, analysis_status,
                  flags_json, checks_json, note, date_done, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    candidate_id,
                    url,
                    "youtube",
                    video_id,
                    item["title"],
                    item["channel_id"],
                    item["channel_name"],
                    item["duration_ms"],
                    item["resolution_label"],
                    thumb,
                    item["category"],
                    item["stage"],
                    item.get("duplicate_status", "unchecked"),
                    "continue" if item["stage"] in {"anti", "rejected"} else None,
                    "not_started",
                    json.dumps(item.get("flags", []), ensure_ascii=False),
                    json.dumps(item.get("checks", []), ensure_ascii=False),
                    item.get("note"),
                    "04.12.2026" if item["stage"] == "done" else None,
                    now,
                    now,
                ),
            )
            audit(conn, "candidate", candidate_id, "demo_seeded", {"url": url})
            inserted += 1
    return inserted