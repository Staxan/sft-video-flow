# Testing and acceptance

## 1. Test layers

### Unit tests

- URL normalization;
- state transitions;
- report serialization;
- artifact threshold calculations;
- setting validation;
- secret redaction.

### Integration tests

- SQLite migrations;
- API contracts;
- MCP tool calls;
- scheduler leases;
- provider mapping;
- export files.

### End-to-end tests

Use Playwright against a temporary SQLite database and a temporary media directory.

Required flows:

1. Import candidate.
2. Open YouTube link.
3. Move to anti-duplicate.
4. Verify click-to-copy.
5. Mark new.
6. Run fixture analysis.
7. Confirm one artifact.
8. Move another candidate to ready.
9. Verify date sections.
10. Switch theme.
11. Create task.
12. Restart server and verify persistence.

## 2. Fixtures

Create local fixtures only. No copyrighted long video is committed.

Fixture types:

- clean short clip;
- intentionally blocky clip produced from a generated gradient;
- overexposed clip;
- dark clip;
- silent clip;
- clipping audio;
- watermark frame image;
- fake report with timestamps;
- mock provider JSON.

A script may generate the video fixtures with FFmpeg:

```bash
ffmpeg -f lavfi -i testsrc2=size=1280x720:rate=24 -t 6 ...
```

## 3. Quality gates

Every pull request must pass:

```bash
uv run ruff check .
uv run pytest -q
uv run python scripts/check_no_secrets.py
node --check src/sft_video_flow/web/static/app.js
```

Nightly:

```bash
uv run pytest -q -m "e2e"
```

Packaging:

```bash
uv run python scripts/validate_plugin.py
claude plugin validate .
hermes plugins doctor .
```

## 4. Artifact test policy

A detector cannot pass acceptance only by returning a score.

Acceptance requires:

- known fixture;
- expected timestamp;
- expected region;
- false-positive check on a clean fixture;
- a note describing whether the result is heuristic or model-based.

## 5. Performance targets

For a 10-minute 1080p video on a typical laptop:

- metadata probe: under 3 seconds;
- frame extraction: under 90 seconds at the basic profile;
- visual metrics: under 120 seconds;
- audio metrics: under 30 seconds;
- UI remains responsive while worker runs.

These are targets, not guarantees. Measure and document actual timings.

## 6. Acceptance criteria

### Queue

- 100 candidates can be loaded without visible lag.
- Search and stage filters respond under 200 ms locally.
- Stage change persists after restart.

### Anti-duplicate

- A single click copies a clean URL.
- No navigation occurs on the same click.
- Duplicate cannot move to review.
- Database writes require an explicit human action.

### Review

- Each suspected artifact has a timestamp.
- Clicking a timestamp opens the correct video position when supported.
- A false-positive decision is stored separately from the original detector result.
- A confirmed critical artifact prevents a ready transition.

### Themes

- Light and dark have equivalent information hierarchy.
- No state is encoded by color alone.
- Theme choice persists.
- First paint does not flash the wrong theme.

### Portability

- The package launches from a directory outside the repository.
- Plugin-relative commands work.
- Data is stored outside the plugin root.
- No absolute developer path is required.
- Windows launcher is tested on Windows or explicitly marked untested.

## 7. Release checklist

- [ ] Clean install from tag.
- [ ] Clean install from wheel.
- [ ] Hermes plugin install.
- [ ] Claude Code marketplace install.
- [ ] Generic MCP launch.
- [ ] Standalone UI launch.
- [ ] Manual import workflow.
- [ ] Search workflow with network available.
- [ ] Search failure workflow with network blocked.
- [ ] Theme screenshots.
- [ ] README commands verified.
- [ ] No secrets in git history.
- [ ] License confirmed.
- [ ] Public/private visibility confirmed.