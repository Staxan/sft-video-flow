# Architecture

## 1. Design constraints

- Local-first by default.
- One repository, multiple entrypoints.
- No frontend build step required for installation.
- Python 3.11+ runtime.
- SQLite as the source of truth.
- MCP as the portable agent interface.
- Web and CLI share the same services.
- Analysis is optional at install time and configurable at runtime.
- Every external side effect must be explicit and auditable.

## 2. System context

```text
+-------------------+       +-------------------+
| Web UI            |       | Agent / MCP client|
| light and dark    |       | Hermes, Claude,   |
| themes            |       | other MCP clients |
+---------+---------+       +---------+---------+
          |                           |
          | HTTP/JSON/SSE             | MCP stdio
          v                           v
+------------------------------------------------+
| Application core                               |
| - queue state machine                          |
| - task scheduler                               |
| - URL normalization                            |
| - review orchestration                         |
| - report model                                 |
+----------------------+-------------------------+
                       |
        +--------------+--------------+
        |                             |
        v                             v
+---------------+            +------------------+
| SQLite        |            | Worker           |
| candidates    |            | search           |
| tasks         |            | download         |
| reports       |            | ffmpeg/opencv    |
| settings      |            | audio heuristics |
+---------------+            +------------------+
```

## 3. Repository layout

```text
.
├── plugin.json                    # Agent Plugins v1 manifest
├── mcp.json                       # Portable stdio MCP definition
├── .claude-plugin/
│   ├── plugin.json                # Claude Code manifest
│   └── marketplace.json           # Claude Code marketplace
├── .mcp.json                      # Claude Code MCP definition
├── skills/
│   ├── sft-video-review/
│   │   ├── SKILL.md
│   │   └── references/
│   └── video-block-qa/
│       └── SKILL.md
├── src/sft_video_flow/
│   ├── __init__.py
│   ├── app.py
│   ├── cli.py
│   ├── mcp_server.py
│   ├── config.py
│   ├── db.py
│   ├── migrations/
│   ├── models.py
│   ├── repositories/
│   ├── services/
│   │   ├── queue.py
│   │   ├── tasks.py
│   │   ├── urls.py
│   │   ├── review.py
│   │   └── export.py
│   ├── providers/
│   │   ├── base.py
│   │   ├── ytdlp.py
│   │   ├── youtube_api.py
│   │   └── manual.py
│   ├── analysis/
│   │   ├── probe.py
│   │   ├── sampling.py
│   │   ├── visual.py
│   │   ├── audio.py
│   │   ├── report.py
│   │   └── runner.py
│   └── web/
│       ├── routes/
│       ├── templates/
│       └── static/
├── tests/
├── docs/
├── scripts/
├── pyproject.toml
└── README.md
```

## 4. Runtime components

### 4.1 Web application

- FastAPI.
- Uvicorn.
- Server-rendered shell plus static ES modules.
- No Node build step.
- Binds to `127.0.0.1` by default.
- Streams task progress through Server-Sent Events.

### 4.2 CLI

Commands:

```text
sft-video-flow serve
sft-video-flow worker
sft-video-flow import <url>
sft-video-flow check <url>
sft-video-flow analyze <candidate-id>
sft-video-flow export --format csv
sft-video-flow doctor
```

### 4.3 MCP server

The MCP server is a thin adapter over application services.

Initial tools:

- `sft_create_task`
- `sft_list_tasks`
- `sft_run_task`
- `sft_import_candidate`
- `sft_list_candidates`
- `sft_get_candidate`
- `sft_move_candidate`
- `sft_mark_duplicate`
- `sft_start_analysis`
- `sft_get_report`
- `sft_export_candidates`
- `sft_get_settings`
- `sft_update_settings`

The MCP server must not expose an "auto-add to anti-duplicate" tool in v1.

### 4.4 Worker

The worker is a separate process so that browser requests do not block.

Responsibilities:

- execute scheduled tasks;
- search candidates;
- download allowed media;
- run ffprobe and ffmpeg;
- sample frames;
- run optional visual metrics;
- run audio checks;
- persist a report and progress events.

Only one worker should own a task at a time. Use database leases with a heartbeat and expiry.

## 5. Data model

### 5.1 candidates

```sql
CREATE TABLE candidates (
  id TEXT PRIMARY KEY,
  canonical_url TEXT NOT NULL UNIQUE,
  provider TEXT NOT NULL,
  provider_video_id TEXT,
  title TEXT NOT NULL,
  channel_id TEXT,
  channel_name TEXT,
  duration_ms INTEGER,
  width INTEGER,
  height INTEGER,
  resolution_label TEXT,
  published_at TEXT,
  thumbnail_url TEXT,
  category TEXT,
  language TEXT,
  stage TEXT NOT NULL,
  duplicate_status TEXT NOT NULL DEFAULT 'unchecked',
  duplicate_checked_at TEXT,
  manual_decision TEXT,
  analysis_status TEXT NOT NULL DEFAULT 'not_started',
  report_json TEXT,
  notes TEXT,
  source_task_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
```

### 5.2 artifacts

```sql
CREATE TABLE artifacts (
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
```

### 5.3 tasks

```sql
CREATE TABLE tasks (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  queries_json TEXT NOT NULL,
  languages_json TEXT NOT NULL,
  target_count INTEGER NOT NULL,
  per_channel_limit INTEGER NOT NULL DEFAULT 10,
  scheduled_at TEXT,
  timezone TEXT NOT NULL DEFAULT 'Europe/Moscow',
  status TEXT NOT NULL,
  progress_current INTEGER NOT NULL DEFAULT 0,
  progress_total INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  lease_owner TEXT,
  lease_expires_at TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
```

### 5.4 audit_events

```sql
CREATE TABLE audit_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  entity_type TEXT NOT NULL,
  entity_id TEXT NOT NULL,
  event_type TEXT NOT NULL,
  payload_json TEXT,
  created_at TEXT NOT NULL
);
```

## 6. State machine

Allowed candidate transitions:

```text
new -> anti
new -> rejected
anti -> verify
anti -> rejected
anti -> new
verify -> ready
verify -> rejected
ready -> verify
rejected -> new
```

Any transition writes an audit event.

Moving to `anti` records `manual_decision=continue`.

Moving from `anti` to `verify` requires `duplicate_status=new`.

Moving to `rejected` requires a rejection code.

## 7. URL normalization

Accept:

- `youtube.com/watch?v=...`
- `youtu.be/...`
- `youtube.com/shorts/...` for detection and rejection
- `vkvideo.ru/video-...`
- `vkvideo.ru/playlist/.../video-...` and normalize to the video URL

Remove:

- `t`, `start`, `si`, `feature`, `pp` and tracking query parameters;
- playlist wrappers;
- fragments.

Reject:

- Shorts;
- live URLs;
- playlist-only URLs;
- mirrors that visibly embed another platform UI.

## 8. Preliminary review service

The service returns structured flags, not a final verdict.

```json
{
  "candidate_id": "c_01",
  "checks": [
    {"key": "resolution", "status": "pass", "value": "2160p"},
    {"key": "watermark", "status": "unknown", "value": null},
    {"key": "dubbing", "status": "warning", "value": "auto-dub suspected"}
  ],
  "recommendation": "manual_continue"
}
```

Recommendation values:

- `manual_continue`
- `manual_reject`
- `needs_more_review`

## 9. Analysis pipeline

### 9.1 Probe

- `ffprobe -show_streams -show_format -of json`
- capture duration, resolution, FPS, bitrate, codecs, audio channels.

### 9.2 Sampling

- one frame every 2 seconds by default for long videos;
- denser sampling for scenes with high motion;
- high-risk texture sampling on skin, sky, water, walls, fabric, fur, gradients;
- maximum frame budget configurable.

### 9.3 Visual checks

Baseline, no model download:

- FFmpeg `blockdetect`;
- FFmpeg `blurdetect`;
- FFmpeg `signalstats`;
- FFmpeg `blackdetect`;
- OpenCV local variance and flat-region detection;
- grid periodicity on 8, 16, and 32 pixel intervals;
- edge discontinuity score;
- exposure and saturation histograms;
- duplicate-frame detection.

Optional profiles:

- `basic`: no model weights;
- `balanced`: DOVER-Mobile or UVQ small model;
- `deep`: larger no-reference quality model and artifact segmentation.

### 9.4 Audio checks

FFmpeg and Python only:

- clipping;
- peak and RMS;
- silence detection;
- hiss and hum profile;
- stereo phase issues;
- target-to-background ratio estimate;
- speech presence;
- speed and duration consistency.

Optional:

- Whisper transcription;
- language detection;
- lip-sync scoring;
- AI voice heuristics.

### 9.5 Report

Each artifact includes:

- code;
- severity;
- start and end timestamp;
- bounding box when localizable;
- confidence;
- explanation;
- thumbnail or frame path;
- whether the artifact is confirmed by a model or only heuristic.

## 10. Security boundaries

- Bind to loopback by default.
- No arbitrary path from HTTP input.
- Downloads only into the configured data directory.
- Allowlist providers.
- Validate URLs before download.
- Use a per-install CSRF token for mutating requests.
- Keep secrets out of logs.
- Redact tokens in error messages.
- Provide a `--read-only` mode for screenshots and demos.

## 11. Compatibility strategy

### Portable core

Root `plugin.json`, `mcp.json`, and `skills/` follow Agent Plugins v1.

### Hermes

Hermes loads the portable package and namespaces the skills. The MCP server provides queue tools.

### Claude Code

Claude Code loads `.claude-plugin/plugin.json`, `.mcp.json`, and the same `skills/` tree. The repository also exposes `.claude-plugin/marketplace.json`.

### Other agents

Any MCP client can launch the server from `mcp.json`. Clients without MCP can use the CLI.

## 12. Trade-offs

- SQLite instead of Postgres: simpler installation, enough for one user.
- Vanilla frontend instead of React: no build step and lower maintenance.
- No bundled large models: predictable install size, optional deep analysis.
- Manual anti-duplicate gate: slower, but prevents accidental database writes.
- Local-only by default: safer, but remote access requires explicit configuration.