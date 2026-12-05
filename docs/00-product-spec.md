# Product specification

## 1. Goal

Build a local-first review queue that helps one human reviewer process SFT video candidates faster without hiding evidence or making irreversible decisions automatically.

The product must:

1. Accept a search task.
2. Find candidate videos.
3. Reject obvious hard-stop cases early.
4. Hand links to the human for a quick decision.
5. Let the human check duplicates before expensive analysis.
6. Run a detailed artifact review on survivors.
7. Show exact timestamps and evidence.
8. Record the human verdict.
9. Keep the final queue organized by date.

## 2. Operating principle

The human reviewer is the final authority.

The software can:

- search;
- normalize links;
- prefilter;
- copy links;
- run local checks;
- flag suspicious regions;
- produce reports;
- suggest a verdict.

The software must not:

- silently accept a video;
- silently reject a video when confidence is low;
- add a link to the production anti-duplicate database without explicit confirmation;
- claim that a platform-compressed copy is identical to the original camera file;
- treat an automated artifact score as an indisputable artifact.

## 3. Core workflow

```text
Task created
    |
    v
Candidate search
    |
    v
Metadata and preliminary filter
    |
    v
Stage: new
    |
    v
Human quick decision
    |
    v
Stage: anti-duplicate
    |
    +--> duplicate -> rejected
    |
    +--> new -> full review
                  |
                  v
             artifact report
                  |
          +-------+--------+
          |                |
       confirmed        not confirmed
          |                |
          v                v
      rejected           ready
```

## 4. Stages

### 4.1 New

A candidate that survived initial metadata filtering.

Required fields:

- canonical URL;
- title;
- channel name and ID;
- duration;
- available resolution;
- category;
- source task;
- preliminary flags.

Primary actions:

- open on YouTube;
- move to anti-duplicate;
- remove from queue.

### 4.2 Anti-duplicate

The stage exists to check whether the link already exists in the external database.

Primary action:

- clicking the title, thumbnail, copy icon, or primary button copies the clean URL.

Secondary actions:

- mark duplicate;
- return to new;
- move to full review after the human has confirmed that the link is new.

The application must not open YouTube on a normal click at this stage.

### 4.3 Full review

The analysis engine processes the candidate and creates a report.

Report requirements:

- artifact code;
- severity;
- timestamp range;
- affected region;
- confidence;
- explanation;
- evidence frame when possible;
- explicit list of unchecked criteria.

Primary actions:

- confirm artifact;
- mark artifact as false positive;
- mark candidate ready;
- reject candidate.

### 4.4 Ready

The candidate passed the human review.

Primary actions:

- open on YouTube;
- copy URL;
- export;
- move back to review when the report changes.

### 4.5 Rejected

The candidate has a confirmed hard-stop or duplicate.

Required fields:

- rejection code;
- human-readable reason;
- stage where it was rejected;
- timestamp.

## 5. UI requirements

### 5.1 Layout

Desktop layout:

- narrow dark navigation rail;
- wide main workspace;
- optional details inspector on the right.

Tabs are the primary stage navigation:

- New;
- Anti-duplicate;
- Review;
- Ready;
- Rejected.

Tasks are a separate navigation destination.

### 5.2 Themes

Supported modes:

- light;
- dark;
- system.

Theme selection must persist per profile.

Theme tokens must cover:

- canvas;
- surface;
- elevated surface;
- text;
- muted text;
- border;
- accent;
- success;
- warning;
- danger;
- focus ring;
- overlay;
- thumbnail fallback.

No theme may depend on color alone to communicate state.

### 5.3 Accessibility

- Full keyboard navigation.
- Visible focus ring.
- Buttons have accessible names.
- Toasts are announced with `aria-live`.
- Minimum contrast target: WCAG AA.
- Reduced-motion preference respected.
- The interface must remain usable at 1280x720 and at 200% browser zoom.

### 5.4 Responsive behavior

The primary supported environment is a laptop or desktop. Mobile support is a convenience, not a promise of full collection workflow compliance.

## 6. Task model

A task contains:

- name;
- category;
- search phrases;
- languages;
- target number of candidates;
- per-channel limit, default 10;
- publish date filter;
- duration range;
- schedule time;
- timezone;
- status;
- progress;
- last error.

Task states:

- draft;
- scheduled;
- running;
- waiting_for_human;
- completed;
- failed;
- cancelled.

Tasks must be recoverable after restart.

## 7. Preliminary review

The preliminary review is intentionally shallow and cheap.

Checks:

- canonical URL;
- duplicate of another candidate inside the queue;
- resolution at or above 1080p;
- duration;
- Shorts or live detection;
- obvious watermark or logo;
- overlaid text, captions, titles;
- description claims;
- dubbing or auto-dubbing;
- lip-sync mismatch when observable;
- explicit AI labels or unmistakable generative artifacts;
- hard-stop category.

The preliminary review must not claim full artifact coverage.

## 8. Full review

The full review is run only after the human approves continuing and the external duplicate check passes.

It covers, when technically available:

- blocking;
- pixelation;
- posterization;
- chromatic aberration;
- low complexity;
- foreground artifact;
- defocus and blur;
- overexposure and darkness;
- cuts and double exposure;
- frame rate and motion;
- audio clipping, hum, hiss, echo, sync;
- target sound presence;
- AI voice indicators.

Every finding must include a timestamp and a confidence. Unverified findings must be labelled as suspicion, not fact.

## 9. Search and provider rules

### 9.1 Default

Use a provider abstraction. The first provider is `yt-dlp` search, requiring no API key.

### 9.2 Optional

Support a YouTube Data API provider with a user-supplied key for more stable metadata.

### 9.3 Failure behavior

If YouTube blocks search or download:

- show a clear error;
- preserve the task;
- offer manual URL import;
- never fabricate candidates or metadata;
- allow a user to retry after authentication is refreshed.

### 9.4 Channel limit

The queue must count unique candidates per channel and warn when the configured limit is reached.

## 10. Anti-duplicate integration

Phase 1:

- human opens the external service manually;
- the application makes copying as fast as possible;
- the human records `new` or `duplicate`.

Phase 2:

- optional adapter for the external service;
- disabled by default;
- never auto-adds entries;
- logs every request and response status.

## 11. Settings

Required settings:

- display name for exports;
- default project ID;
- default per-channel limit;
- theme;
- timezone;
- data directory;
- optional YouTube API key;
- optional anti-duplicate endpoint configuration;
- analysis profile;
- retention period for downloaded media;
- scheduler enabled or disabled;
- default locale.

Secrets must not be written to Git, plain JSON exports, logs, or screenshots.

## 12. Export

Supported exports:

- clipboard;
- CSV;
- JSON backup;
- date-grouped text list.

Export fields:

- URL;
- title;
- channel;
- category;
- stage;
- rejection code;
- report summary;
- added date;
- reviewed date.

## 13. Definition of done for v0.1

- Search or manual import creates candidates.
- Queue persists in SQLite.
- All five stages work.
- Anti-duplicate stage copies with one click.
- Light, dark, and system themes work.
- Task scheduling works locally.
- MCP tools expose queue operations.
- Hermes and Claude Code installation are documented and tested.
- Unit and end-to-end tests pass in CI.
- No production credentials are required to launch the app in manual-import mode.