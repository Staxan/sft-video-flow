from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from pathlib import Path

APP_NAME = "sft-video-flow"


def default_data_dir() -> Path:
    override = os.environ.get("SFT_VIDEO_FLOW_HOME")
    if override:
        return Path(override).expanduser().resolve()

    system = platform.system()
    if system == "Windows":
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / APP_NAME
    elif system == "Darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    return Path.home() / ".local" / "share" / APP_NAME


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path
    host: str = "127.0.0.1"
    port: int = 8766
    demo: bool = False
    enrich_metadata: bool = True

    @classmethod
    def load(cls) -> AppConfig:
        return cls(
            data_dir=default_data_dir(),
            host=os.environ.get("SFT_VIDEO_FLOW_HOST", "127.0.0.1"),
            port=int(os.environ.get("SFT_VIDEO_FLOW_PORT", "8766")),
            demo=os.environ.get("SFT_VIDEO_FLOW_DEMO", "").lower() in {"1", "true", "yes"},
            enrich_metadata=os.environ.get("SFT_VIDEO_FLOW_ENRICH_METADATA", "1").lower()
            not in {"0", "false", "no"},
        )

    @property
    def db_dir(self) -> Path:
        return self.data_dir / "db"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    @property
    def frames_dir(self) -> Path:
        return self.data_dir / "frames"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def reviews_dir(self) -> Path:
        return self.data_dir / "reviews"

    @property
    def db_path(self) -> Path:
        return self.db_dir / "sft-video-flow.sqlite3"

    def ensure_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.db_dir,
            self.media_dir,
            self.frames_dir,
            self.logs_dir,
            self.exports_dir,
            self.reviews_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)
