# SFT Video Flow

Portable plugin and local web application for assisted search, triage, duplicate checking, artifact review, and handoff of SFT video candidates.

> Status: planning. The implementation starts only after the plan in `docs/03-implementation-plan.md` is approved.

## What it will do

- Search YouTube candidates from task definitions.
- Keep a persistent queue of links across browser and agent sessions.
- Move candidates through explicit stages:
  - new
  - anti-duplicate
  - full review
  - ready
  - rejected
- Copy links on the anti-duplicate stage with one click.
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