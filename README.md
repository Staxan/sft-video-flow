# КАДР (KADR)

КАДР - портативный плагин и локальное веб-приложение для поиска, первичного отсева, проверки дублей, анализа артефактов и передачи SFT-видеокандидатов.

> Status: Phase 1 implemented. The local queue, SQLite persistence, four-stage web interface, bulk import, automatic channel lookup, settings, light/dark/system themes, and task records are working. Search automation, artifact analysis, MCP packaging, and host installers remain planned.

## Current app

The working application is in `src/sft_video_flow/`.

Run locally:

```bash
uv sync --extra dev
uv run sft-video-flow serve --demo
```

Open `http://127.0.0.1:8766`.

Without demo data:

```bash
uv run sft-video-flow serve
```

Data is stored outside the repository:

- Linux: `~/.local/share/sft-video-flow`
- macOS: `~/Library/Application Support/sft-video-flow`
- Windows: `%LOCALAPPDATA%/sft-video-flow`

Override with `SFT_VIDEO_FLOW_HOME`.

## What it will do

- Search YouTube candidates from task definitions.
- Keep a persistent queue of links across browser and agent sessions.
- Move candidates through explicit stages:
  - new
  - done
  - rejected
- Check blockiness from the `new` stage and move straight to `done`.
- Copy the link on `new` for the external anti-duplicate service.
- Import one or many links at once; channel, duration and available resolution are resolved from YouTube metadata.
- Return items from `done` or `rejected` back to `new`.
- Filter by today / 7 days / 30 days / all; 50 items per page.
- Check the local database before adding or searching for links.
- Preserve per-channel limits and normalized links.
- Run a preliminary checklist before handing links to the human reviewer.
- Run a deeper local analysis after the human confirms the candidate.
- Produce reports with artifact codes, timestamps, confidence, and evidence frames.
- Schedule recurring search and review tasks.
- Ship light and dark themes.
- Expose the same core through:
  - a local web UI;
  - a CLI;
  - an MCP server;
  - portable Agent Plugins v1 packaging.

## Windows host

Run КАДР natively on Windows, not only inside WSL:

```text
windows\Install-KADR.bat
windows\Start-KADR.bat
```

The app opens at `http://127.0.0.1:8767` and on the local network at `http://192.168.1.140:8767`.

See `windows/README.md`.

## Install targets

The same repository is intended to support:

- Hermes Agent through Agent Plugins v1 and MCP.
- Claude Code through a plugin marketplace and MCP.
- Other MCP-compatible agents through the root `mcp.json`.
- Standalone use through the Python CLI and local web server.

See `docs/02-plugin-packaging.md` for the compatibility matrix and installation design.

## Planned quick start

```bash
uvx --from git+https://github.com/Staxan/sft-video-flow sft-video-flow serve
```

Then open `http://127.0.0.1:8765`.

## Documentation

- `docs/00-product-spec.md` - scope, workflow, states, UI requirements.
- `docs/01-architecture.md` - modules, data model, API, analysis pipeline.
- `docs/02-plugin-packaging.md` - Hermes, Claude Code, MCP, and standalone packaging.
- `docs/03-implementation-plan.md` - phased, testable implementation plan.
- `docs/04-testing-and-acceptance.md` - quality gates and acceptance criteria.
- `docs/05-security-and-privacy.md` - local-first security model.
- `docs/prototype/index.html` - approved visual prototype.
- `docs/assets/prototype.png` - desktop reference image.

## Non-goals for the first release

- Replacing the human reviewer.
- Automatically adding links to the production anti-duplicate database.
- Guaranteeing detection of every artifact from a compressed platform copy.
- Shipping large model weights in the Git repository.
- Circumventing platform authentication or access controls.