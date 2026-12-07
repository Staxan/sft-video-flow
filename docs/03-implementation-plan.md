# КАДР (KADR) implementation plan

> Execution rule: implement task by task, run the verification command, and commit after each task. Do not start the next task with a failing test or an undocumented deviation.

**Goal:** deliver a portable, local-first SFT video queue with a functional web UI, persistent database, scheduled search tasks, staged manual review, artifact reports, and plugin packaging for Hermes, Claude Code, and generic MCP clients.

**Architecture:** Python 3.11 application with FastAPI, SQLite, a separate worker, a shared service layer, vanilla ES-module frontend, MCP server, and Agent Plugins v1 packaging.

**Primary stack:** Python, FastAPI, Uvicorn, SQLite, Pydantic, vanilla JavaScript, FFmpeg, OpenCV, pytest, Playwright.

**Current baseline:** `docs/prototype/index.html` is the approved visual reference. `docs/assets/prototype.png` is the desktop reference.

---

## 0. Delivery strategy

### Milestone M0: repository and plan

- repository initialized;
- documentation approved;
- no application code yet.

### Milestone M1: usable local queue

Target: 1-2 working days.

- SQLite persistence;
- web UI;
- five stages;
- theme switch;
- copy behavior in anti-duplicate;
- manual URL import.

### Milestone M2: search and tasks

Target: 2-3 working days.

- task creation;
- scheduled worker;
- YouTube search provider;
- metadata prefilter;
- channel limit.

### Milestone M3: analysis

Target: 3-5 working days.

- probe;
- frame sampling;
- blocking, blur, exposure, complexity;
- audio checks;
- report with timestamps and evidence.

### Milestone M4: plugin release

Target: 2-3 working days.

- Agent Plugins v1;
- Hermes install test;
- Claude Code install test;
- generic MCP test;
- v0.1.0 release.

---

## Phase 1. Repository foundation

### Task 1.1: Create the Python package skeleton

**Objective:** make the repository importable and installable.

**Files:**

- Create: `pyproject.toml`
- Create: `src/sft_video_flow/__init__.py`
- Create: `src/sft_video_flow/__main__.py`
- Create: `src/sft_video_flow/config.py`
- Create: `tests/test_package.py`

**Steps:**

1. Add project metadata, Python `>=3.11`, and the `src` layout.
2. Add runtime dependencies:
   - `fastapi`
   - `uvicorn[standard]`
   - `pydantic`
   - `pydantic-settings`
   - `httpx`
   - `jinja2`
   - `python-multipart`
   - `mcp`
3. Add optional extras:
   - `analysis`: `numpy`, `opencv-python-headless`, `Pillow`
   - `search`: `yt-dlp`
   - `dev`: `pytest`, `pytest-asyncio`, `pytest-cov`, `ruff`, `playwright`
4. Add `sft-video-flow = "sft_video_flow.cli:main"` as a script.
5. Add a smoke test that imports the package.

**Verify:**

```bash
uv sync --extra dev
uv run pytest tests/test_package.py -q
uv run sft-video-flow --version
```

Expected: tests pass and a version is printed.

**Commit:** `chore: scaffold python package`

### Task 1.2: Add configuration and data directories

**Objective:** separate application code, data, cache, and logs.

**Files:**

- Modify: `src/sft_video_flow/config.py`
- Create: `tests/test_config.py`

**Rules:**

- `SFT_VIDEO_FLOW_HOME` overrides the data root.
- Default root:
  - Linux: `~/.local/share/sft-video-flow`
  - macOS: `~/Library/Application Support/sft-video-flow`
  - Windows: `%LOCALAPPDATA%/sft-video-flow`
- Create subdirectories:
  - `db/`
  - `media/`
  - `frames/`
  - `logs/`
  - `exports/`

**Verify:**

```bash
SFT_VIDEO_FLOW_HOME=/tmp/sft-test uv run pytest tests/test_config.py -q
```

Expected: directories are created under the override path.

**Commit:** `feat: add configuration and data paths`

### Task 1.3: Add CI

**Files:**

- Create: `.github/workflows/ci.yml`

**Pipeline:**

- Python 3.11 and 3.12.
- `uv sync --extra dev`.
- `ruff check`.
- `pytest`.
- `node --check` for committed JavaScript modules.
- Upload coverage artifact.

**Verify:**

```bash
gh workflow run ci.yml
gh run watch
```

Expected: green workflow.

**Commit:** `ci: add python test workflow`

---

## Phase 2. Database and queue

### Task 2.1: Add the initial schema

**Files:**

- Create: `src/sft_video_flow/db.py`
- Create: `src/sft_video_flow/migrations/001_initial.sql`
- Create: `tests/test_db_migrations.py`

**Steps:**

1. Enable `PRAGMA foreign_keys=ON`.
2. Enable WAL mode.
3. Create:
   - `schema_migrations`
   - `candidates`
   - `artifacts`
   - `tasks`
   - `audit_events`
4. Apply migrations in transaction.
5. Add indexes on stage, duplicate status, channel ID, task ID, created time.

**Verify:**

```bash
uv run pytest tests/test_db_migrations.py -q
```

Expected: a temporary database has all tables and indexes.

**Commit:** `feat: add sqlite schema and migrations`

### Task 2.2: Implement the candidate repository

**Files:**

- Create: `src/sft_video_flow/models.py`
- Create: `src/sft_video_flow/repositories/candidates.py`
- Create: `tests/test_candidate_repository.py`

**Required methods:**

- `create`
- `get`
- `get_by_canonical_url`
- `list_by_stage`
- `update_stage`
- `set_duplicate_status`
- `set_report`
- `delete`

**Verify:**

```bash
uv run pytest tests/test_candidate_repository.py -q
```

Expected: CRUD and uniqueness tests pass.

**Commit:** `feat: add candidate repository`

### Task 2.3: Normalize URLs

**Files:**

- Create: `src/sft_video_flow/services/urls.py`
- Create: `tests/test_urls.py`

**Cases:**

- YouTube watch URL with `t`, `si`, and playlist parameters;
- `youtu.be`;
- YouTube Shorts;
- VK video;
- VK playlist wrapper;
- invalid URL;
- non-allowlisted provider.

**Rule:** canonical URL is stored without tracking parameters.

**Verify:**

```bash
uv run pytest tests/test_urls.py -q
```

Expected: all fixtures normalize deterministically.

**Commit:** `feat: normalize video urls`

### Task 2.4: Implement the state machine

**Files:**

- Create: `src/sft_video_flow/services/queue.py`
- Create: `tests/test_queue_state.py`

**Transitions:**

```text
new -> done
new -> rejected
done -> new
done -> rejected
rejected -> new
```

**Rules:**

- invalid transition raises `InvalidTransition`;
- the anti-duplicate tab was removed: copy the link from `new` and check it in the external service;
- `new` can go straight to `done` with or without a block review;
- `done` and `rejected` can be returned to `new`;
- every transition writes an audit event.

**Verify:**

```bash
uv run pytest tests/test_queue_state.py -q
```

Expected: every valid and invalid transition is covered.

**Commit:** `feat: enforce candidate state transitions`

### Task 2.5: Add the audit log

**Files:**

- Create: `src/sft_video_flow/repositories/audit.py`
- Create: `tests/test_audit.py`

**Events:**

- candidate created;
- stage changed;
- duplicate marked;
- report generated;
- human verdict recorded;
- export generated.

**Verify:**

```bash
uv run pytest tests/test_audit.py -q
```

**Commit:** `feat: add audit trail`

---

## Phase 3. API and web shell

### Task 3.1: Add the FastAPI application

**Files:**

- Create: `src/sft_video_flow/app.py`
- Create: `src/sft_video_flow/web/routes/health.py`
- Create: `tests/test_health.py`

**Endpoints:**

- `GET /healthz`
- `GET /readyz`

**Verify:**

```bash
uv run uvicorn sft_video_flow.app:app --port 8765
curl -s http://127.0.0.1:8765/healthz
```

Expected: `{"status":"ok"}`.

**Commit:** `feat: add fastapi health endpoints`

### Task 3.2: Add candidate API

**Files:**

- Create: `src/sft_video_flow/web/routes/candidates.py`
- Create: `tests/test_api_candidates.py`

**Endpoints:**

- `GET /api/candidates?stage=...`
- `POST /api/candidates/import`
- `GET /api/candidates/{id}`
- `POST /api/candidates/{id}/stage`
- `POST /api/candidates/{id}/duplicate`
- `GET /api/candidates/{id}/report`

**Verify:**

```bash
uv run pytest tests/test_api_candidates.py -q
```

Expected: contract tests pass.

**Commit:** `feat: add candidate api`

### Task 3.3: Build the application shell and themes

**Files:**

- Create: `src/sft_video_flow/web/templates/index.html`
- Create: `src/sft_video_flow/web/static/app.css`
- Create: `src/sft_video_flow/web/static/app.js`
- Create: `src/sft_video_flow/web/static/theme.js`
- Create: `tests/e2e/test_theme.py`

**Requirements:**

- light theme;
- dark theme;
- system theme;
- persisted selection;
- `data-theme` on the root element;
- no flash of wrong theme on first paint;
- responsive top tabs;
- desktop three-panel layout where width permits.

**Verify:**

```bash
uv run pytest tests/e2e/test_theme.py -q
```

**Commit:** `feat: add themed application shell`

### Task 3.4: Implement the New stage

**Files:**

- Modify: `src/sft_video_flow/web/static/app.js`
- Create: `tests/e2e/test_new_stage.py`

**Requirements:**

- render candidate rows;
- open YouTube in a new tab;
- move candidate to anti;
- filter by search input;
- show channel counter.

**Verify:**

```bash
uv run pytest tests/e2e/test_new_stage.py -q
```

**Commit:** `feat: implement new candidate stage`

### Task 3.5: Implement the Anti-duplicate stage

**Files:**

- Modify: `src/sft_video_flow/web/static/app.js`
- Create: `tests/e2e/test_anti_stage.py`

**Critical behavior:**

- clicking the title copies the URL;
- clicking the thumbnail copies the URL;
- clicking the copy icon copies the URL;
- no YouTube navigation occurs on normal click;
- primary action moves to review only after `duplicate_status=new`;
- duplicate action moves to rejected.

**Verify:**

```bash
uv run pytest tests/e2e/test_anti_stage.py -q
```

**Commit:** `feat: implement anti-duplicate queue stage`

### Task 3.6: Implement the Review stage

**Files:**

- Modify: `src/sft_video_flow/web/static/app.js`
- Create: `tests/e2e/test_review_stage.py`

**Requirements:**

- show report timestamps;
- evidence links;
- confirm artifact;
- mark false positive;
- move to ready;
- refuse ready if a critical artifact is confirmed.

**Verify:**

```bash
uv run pytest tests/e2e/test_review_stage.py -q
```

**Commit:** `feat: implement artifact review stage`

### Task 3.7: Implement Ready and Rejected

**Files:**

- Modify: `src/sft_video_flow/web/static/app.js`
- Create: `tests/e2e/test_terminal_stages.py`

**Requirements:**

- ready grouped by date, newest first;
- rejected grouped by rejection code;
- restore to new;
- copy link;
- export current view.

**Verify:**

```bash
uv run pytest tests/e2e/test_terminal_stages.py -q
```

**Commit:** `feat: implement ready and rejected stages`

### Task 3.8: Add settings

**Files:**

- Create: `src/sft_video_flow/web/routes/settings.py`
- Create: `src/sft_video_flow/web/static/settings.js`
- Create: `tests/e2e/test_settings.py`

**Settings:**

- display name;
- default project ID;
- per-channel limit;
- theme;
- timezone;
- automation mode;
- media retention;
- optional API keys through environment references only.

**Verify:**

```bash
uv run pytest tests/e2e/test_settings.py -q
```

**Commit:** `feat: add settings`

---

## Phase 4. Search and tasks

### Task 4.1: Define the search provider interface

**Files:**

- Create: `src/sft_video_flow/providers/base.py`
- Create: `tests/test_provider_contract.py`

**Contract:**

```python
class SearchProvider(Protocol):
    def search(self, query: str, limit: int) -> list[CandidateMetadata]: ...
```

**Verify:** contract test with a fake provider.

**Commit:** `feat: add search provider contract`

### Task 4.2: Add manual import

**Files:**

- Create: `src/sft_video_flow/providers/manual.py`
- Create: `tests/test_manual_import.py`

**Requirements:**

- accepts a URL and optional title;
- validates provider;
- normalizes URL;
- rejects duplicates within the local queue;
- creates a candidate in `new`.

**Verify:**

```bash
uv run pytest tests/test_manual_import.py -q
```

**Commit:** `feat: add manual url import`

### Task 4.3: Add yt-dlp search

**Files:**

- Create: `src/sft_video_flow/providers/ytdlp.py`
- Create: `tests/test_ytdlp_provider.py`
- Create: `docs/providers.md`

**Requirements:**

- search without a YouTube API key;
- return only metadata;
- timeouts;
- clear error when YouTube blocks access;
- no silent fallback to fabricated data.

**Verify:**

```bash
uv run pytest tests/test_ytdlp_provider.py -q
```

Network tests must be marked and skipped by default.

**Commit:** `feat: add yt-dlp search provider`

### Task 4.4: Add the task repository and API

**Files:**

- Create: `src/sft_video_flow/repositories/tasks.py`
- Create: `src/sft_video_flow/services/tasks.py`
- Create: `src/sft_video_flow/web/routes/tasks.py`
- Create: `tests/test_tasks.py`

**Requirements:**

- create;
- schedule;
- start;
- progress;
- complete;
- fail;
- cancel;
- recover after restart.

**Verify:**

```bash
uv run pytest tests/test_tasks.py -q
```

**Commit:** `feat: add durable search tasks`

### Task 4.5: Add the task scheduler

**Files:**

- Create: `src/sft_video_flow/services/scheduler.py`
- Create: `tests/test_scheduler.py`

**Requirements:**

- poll due tasks every 30 seconds;
- use a database lease;
- one active owner;
- lease expiry after a configurable timeout;
- no duplicate execution after restart.

**Verify:**

```bash
uv run pytest tests/test_scheduler.py -q
```

**Commit:** `feat: add scheduler leases`

### Task 4.6: Enforce channel limits

**Files:**

- Modify: `src/sft_video_flow/services/tasks.py`
- Create: `tests/test_channel_limit.py`

**Default limit:** 10 candidates per channel.

**Verify:**

```bash
uv run pytest tests/test_channel_limit.py -q
```

**Commit:** `feat: enforce channel candidate limit`

---

## Phase 5. Preliminary review

### Task 5.1: Add structured preliminary checks

**Files:**

- Create: `src/sft_video_flow/services/precheck.py`
- Create: `tests/test_precheck.py`

**Checks:**

- resolution;
- duration;
- Shorts/live;
- explicit AI label;
- title and description text signals;
- hard-stop category;
- duplicates inside the queue.

**Verify:**

```bash
uv run pytest tests/test_precheck.py -q
```

**Commit:** `feat: add preliminary checks`

### Task 5.2: Add an overlay and watermark review flag

**Files:**

- Modify: `src/sft_video_flow/services/precheck.py`
- Create: `docs/analysis/overlays.md`

**Phase 1:** manual/visual flag with evidence frame. OCR is optional and must not be advertised as guaranteed.

**Verify:** unit test for flag mapping.

**Commit:** `feat: add overlay precheck flag`

### Task 5.3: Add dubbing and lip-sync review flags

**Files:**

- Modify: `src/sft_video_flow/services/precheck.py`
- Create: `docs/analysis/audio.md`

**Phase 1:** manual flags and notes. Automated lip-sync is a later experimental profile.

**Verify:** unit test for flag mapping.

**Commit:** `feat: add dubbing precheck flags`

### Task 5.4: Add the preliminary recommendation

**Files:**

- Modify: `src/sft_video_flow/services/precheck.py`
- Create: `tests/test_recommendation.py`

**Values:**

- `manual_continue`
- `manual_reject`
- `needs_more_review`

**Rule:** the recommendation never changes stage automatically.

**Verify:**

```bash
uv run pytest tests/test_recommendation.py -q
```

**Commit:** `feat: add precheck recommendation`

---

## Phase 6. Local analysis

### Task 6.1: Add ffprobe

**Files:**

- Create: `src/sft_video_flow/analysis/probe.py`
- Create: `tests/test_probe.py`

**Requirements:**

- parse JSON;
- detect missing ffprobe;
- return normalized metadata;
- timeout.

**Verify:**

```bash
uv run pytest tests/test_probe.py -q
```

**Commit:** `feat: add ffprobe metadata extraction`

### Task 6.2: Download media safely

**Files:**

- Create: `src/sft_video_flow/services/downloads.py`
- Create: `tests/test_downloads.py`

**Requirements:**

- download only allowlisted providers;
- write only under `media/`;
- size limit;
- timeout;
- cleanup policy;
- no shell interpolation.

**Verify:**

```bash
uv run pytest tests/test_downloads.py -q
```

**Commit:** `feat: add safe media download`

### Task 6.3: Add frame sampling

**Files:**

- Create: `src/sft_video_flow/analysis/sampling.py`
- Create: `tests/test_sampling.py`

**Requirements:**

- one frame every 2 seconds by default;
- maximum 300 frames per video unless configured;
- high-risk regions sampled more densely;
- evidence images stored under `frames/<candidate-id>/`.

**Verify:**

```bash
uv run pytest tests/test_sampling.py -q
```

**Commit:** `feat: add frame sampling`

### Task 6.4: Add baseline visual metrics

**Files:**

- Create: `src/sft_video_flow/analysis/visual.py`
- Create: `tests/test_visual_metrics.py`
- Create: fixtures: `tests/fixtures/visual/`

**Metrics:**

- local variance;
- flat-region ratio;
- 8/16/32 pixel grid periodicity;
- edge discontinuity;
- brightness histogram;
- saturation histogram;
- blur score.

**Verify:**

```bash
uv run pytest tests/test_visual_metrics.py -q
```

**Commit:** `feat: add visual artifact metrics`

### Task 6.5: Add FFmpeg block and blur detection

**Files:**

- Modify: `src/sft_video_flow/analysis/visual.py`
- Create: `tests/test_ffmpeg_filters.py`

**Requirements:**

- `blockdetect`;
- `blurdetect`;
- `signalstats`;
- graceful failure when filter is unavailable.

**Verify:**

```bash
uv run pytest tests/test_ffmpeg_filters.py -q
```

**Commit:** `feat: add ffmpeg quality filters`

### Task 6.6: Add audio checks

**Files:**

- Create: `src/sft_video_flow/analysis/audio.py`
- Create: `tests/test_audio_metrics.py`

**Metrics:**

- clipping;
- peak;
- RMS;
- silence;
- hiss estimate;
- hum estimate;
- speech presence;
- audio duration drift.

**Verify:**

```bash
uv run pytest tests/test_audio_metrics.py -q
```

**Commit:** `feat: add audio artifact metrics`

### Task 6.7: Build the artifact report

**Files:**

- Create: `src/sft_video_flow/analysis/report.py`
- Create: `tests/test_report.py`

**Report rules:**

- every artifact has a code, severity, timestamp, and confidence;
- no artifact without evidence unless marked `unverified`;
- report includes the checked criteria and unchecked criteria;
- report serializes to JSON and Markdown.

**Verify:**

```bash
uv run pytest tests/test_report.py -q
```

**Commit:** `feat: add structured artifact report`

### Task 6.8: Add the analysis runner

**Files:**

- Create: `src/sft_video_flow/analysis/runner.py`
- Create: `tests/test_analysis_runner.py`

**Requirements:**

- idempotent;
- resumable;
- per-candidate lock;
- progress events;
- cleans temporary frames according to retention policy.

**Verify:**

```bash
uv run pytest tests/test_analysis_runner.py -q
```

**Commit:** `feat: add analysis runner`

### Task 6.9: Add optional quality-model profile

**Files:**

- Create: `src/sft_video_flow/analysis/models.py`
- Create: `docs/analysis/models.md`
- Create: `tests/test_models_optional.py`

**Requirements:**

- model weights are not committed;
- model download is explicit;
- offline mode works;
- DOVER/UVQ adapters are optional;
- no model output is treated as a final verdict.

**Verify:**

```bash
uv run pytest tests/test_models_optional.py -q
```

**Commit:** `feat: add optional quality model profile`

---

## Phase 7. MCP and agent integration

### Task 7.1: Add the MCP server

**Files:**

- Create: `src/sft_video_flow/mcp_server.py`
- Create: `tests/test_mcp_tools.py`

**Tools:**

- create task;
- list tasks;
- run task;
- import candidate;
- list candidates;
- get candidate;
- move candidate;
- mark duplicate;
- start analysis;
- get report;
- export;
- get settings;
- update settings.

**Verify:** MCP tool schema test and in-process invocation tests.

**Commit:** `feat: add mcp server`

### Task 7.2: Add the CLI

**Files:**

- Create: `src/sft_video_flow/cli.py`
- Create: `tests/test_cli.py`

**Commands:** listed in `docs/01-architecture.md`.

**Verify:**

```bash
uv run sft-video-flow doctor
uv run sft-video-flow import https://youtu.be/example
```

**Commit:** `feat: add command line interface`

### Task 7.3: Add bundled skills

**Files:**

- Create: `skills/sft-video-review/SKILL.md`
- Create: `skills/sft-video-review/references/`
- Create: `skills/video-block-qa/SKILL.md`

**Rules:**

- copy the reviewed project instructions;
- preserve priority order;
- remove private credentials;
- add a note that automated scores do not replace the human decision.

**Verify:**

- every `SKILL.md` has valid frontmatter;
- no secret patterns found by `scripts/check_no_secrets.py`.

**Commit:** `feat: bundle sft review skills`

---

## Phase 8. Packaging

### Task 8.1: Add Agent Plugins v1 manifests

**Files:**

- Create: `plugin.json`
- Create: `mcp.json`
- Create: `bin/sft-video-flow-mcp`
- Create: `scripts/validate_plugin.py`

**Verify:**

```bash
uv run python scripts/validate_plugin.py
```

Expected: schema validation passes.

**Commit:** `feat: add portable plugin manifests`

### Task 8.2: Add Claude Code adapter

**Files:**

- Create: `.claude-plugin/plugin.json`
- Create: `.claude-plugin/marketplace.json`
- Create: `.mcp.json`
- Create: `docs/install-claude-code.md`

**Verify:**

```bash
claude plugin validate .
```

Expected: validation passes.

**Commit:** `feat: add claude code plugin adapter`

### Task 8.3: Add Hermes diagnostics

**Files:**

- Create: `scripts/test_hermes_install.sh`
- Create: `docs/install-hermes.md`

**Verify:**

```bash
hermes plugins doctor .
hermes plugins list
```

Expected: plugin and MCP tools are visible.

**Commit:** `feat: add hermes install checks`

### Task 8.4: Add standalone installation

**Files:**

- Create: `docs/install-standalone.md`
- Modify: `pyproject.toml`

**Verify:**

```bash
uv build
uv tool install dist/sft_video_flow-*.whl
sft-video-flow --version
```

**Commit:** `docs: add standalone install`

### Task 8.5: Add cross-platform launchers

**Files:**

- Create: `bin/sft-video-flow`
- Create: `bin/sft-video-flow.cmd`
- Create: `bin/sft-video-flow-mcp`
- Create: `bin/sft-video-flow-mcp.cmd`
- Create: `scripts/test_launchers.sh`
- Create: `scripts/test_launchers.ps1`

**Verify:**

- POSIX launcher starts;
- Windows launcher is inspected in CI;
- paths with spaces work;
- no secret or shell interpolation.

**Commit:** `feat: add cross-platform launchers`

---

## Phase 9. End-to-end and release

### Task 9.1: Add full workflow E2E

**Files:**

- Create: `tests/e2e/test_full_workflow.py`

**Scenario:**

1. Create task.
2. Seed candidates.
3. Move one to anti.
4. Copy.
5. Mark new.
6. Run analysis with fixture report.
7. Confirm artifact.
8. Move to rejected.
9. Mark another clean.
10. Move to ready.
11. Verify date grouping.

**Verify:**

```bash
uv run pytest tests/e2e/test_full_workflow.py -q
```

**Commit:** `test: cover full candidate lifecycle`

### Task 9.2: Accessibility and responsive checks

**Files:**

- Create: `tests/e2e/test_accessibility.py`
- Create: `tests/e2e/test_layout.py`

**Checks:**

- keyboard tab order;
- focus visibility;
- labels;
- contrast smoke check;
- 1280x720;
- 1440x900;
- 200% zoom.

**Verify:**

```bash
uv run pytest tests/e2e/test_accessibility.py tests/e2e/test_layout.py -q
```

**Commit:** `test: add accessibility and layout checks`

### Task 9.3: Security checks

**Files:**

- Create: `scripts/check_no_secrets.py`
- Create: `tests/test_security.py`
- Create: `docs/05-security-and-privacy.md`

**Checks:**

- no tokens in tracked files;
- URL allowlist;
- path traversal;
- CSRF;
- loopback bind;
- redacted logs.

**Verify:**

```bash
uv run python scripts/check_no_secrets.py
uv run pytest tests/test_security.py -q
```

**Commit:** `test: add security checks`

### Task 9.4: Release v0.1.0

**Files:**

- Create: `CHANGELOG.md`
- Modify: `README.md`
- Modify: `plugin.json`
- Modify: `.claude-plugin/plugin.json`

**Steps:**

1. Set version `0.1.0`.
2. Update install docs.
3. Build wheel and sdist.
4. Run all tests.
5. Create Git tag `v0.1.0`.
6. Publish GitHub release.

**Verify:**

```bash
git tag v0.1.0
gh release create v0.1.0 --generate-notes
```

Expected: release exists and clean-install test passes from the tag.

**Commit:** `chore: release v0.1.0`

---

## 10. Acceptance checklist

### Functional

- [ ] Create a search task.
- [ ] Import a manual URL.
- [ ] Search returns candidates or a clear provider error.
- [ ] Queue survives restart.
- [ ] Candidate moves through all five stages.
- [ ] Anti-duplicate click copies, not opens.
- [ ] Duplicate is rejected with a code.
- [ ] Full analysis returns timestamps.
- [ ] Human can confirm or dismiss each artifact.
- [ ] Ready list is grouped by date.
- [ ] Themes persist.
- [ ] Export works.

### Packaging

- [ ] `plugin.json` validates.
- [ ] `mcp.json` validates.
- [ ] Hermes loads the plugin.
- [ ] Claude Code loads the plugin.
- [ ] Generic MCP client invokes one tool.
- [ ] Standalone CLI installs.

### Quality

- [ ] Unit tests pass.
- [ ] E2E tests pass.
- [ ] No secrets in tracked files.
- [ ] No critical accessibility failure.
- [ ] No untested path traversal.
- [ ] No automatic anti-duplicate write.

## 11. Risks and mitigations

### YouTube blocks automated access

- Keep manual import available.
- Support optional cookies through user configuration.
- Add YouTube Data API provider as an optional route.
- Never fake metadata.

### Artifact detection produces false positives

- Present evidence frames and timestamps.
- Require human confirmation.
- Calibrate thresholds on a labelled local set.
- Keep automation profiles configurable.

### Large dependencies

- Separate `basic`, `balanced`, and `deep` analysis extras.
- Do not commit model weights.
- Allow offline operation without models.

### Plugin host differences

- Keep a portable root package.
- Add host adapters.
- Test each host in CI or release checklist.
- Document unsupported hosts honestly.

### Privacy of project rules

- Keep the repository public under MIT; keep secrets in environment variables or an untracked local `.env` file.
- Review bundled skills before public release.
- Remove customer identifiers from examples where possible.

## 12. Plan approval gate

Implementation starts after the repository owner approves:

1. product scope;
2. state machine;
3. manual anti-duplicate gate;
4. default per-channel limit of 10;
5. public repository visibility and MIT license.