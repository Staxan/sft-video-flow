# Review dashboard specification

Use this when building or iterating the SFT video review dashboard. The working prototype is a single self-contained HTML file served locally; production should move persistence to SQLite or Postgres.

## Core model
One video is one record that moves through a staged pipeline, not three unrelated lists.

Statuses:
1. `new` — found by the assistant; preliminary checks only.
2. `anti` — user must check the normalized link in the anti-duplicate service.
3. `verify` — assistant performs the full artifact and sound review and returns timestamped findings.
4. `done` — user confirmed no blocking defect; grouped by date.
5. `rejected` — duplicate or confirmed artifact; keep the reason and code.

A separate `tasks` surface handles scheduled search and review jobs.

## Required tabs
- **Новые** — candidate cards, YouTube link, metadata, preliminary flags, per-channel counter, `Дальше`.
- **Анти-дубль** — click-to-copy link, duplicate/new status, `Дубль`, `Назад`, `Дальше`.
- **Проверка** — full review report with timecodes, suspected artifact, confidence, confirm/deny actions.
- **Готово** — accepted links grouped by local date, newest group first, newest item first.
- **Отклонено** — persistent archive with rejection reason and project code.
- **Задачи** — category, key phrases, languages, requested link count, per-channel cap, scheduled time, progress and status.

## Candidate data
`id`, normalized URL, YouTube ID, title, channel name and ID, duration, available resolution, category, date added, status, preliminary flags, full-report findings, duplicate result, notes, timestamps.

## Interaction rules
- In `new`, clicking the title or external icon opens the original video platform immediately.
- In `anti`, the title, thumbnail, row link area and copy button all copy the normalized URL. Clicking the video title must not navigate away because the purpose of this stage is to paste the link into the duplicate-check service.
- In `verify` and `done`, provide a separate external-link icon for opening the source; keep copying as a secondary action.
- `Дальше` only advances one stage; show an undo toast.
- A duplicate moves to rejected, not back into the active queue.
- An artifact is not finally rejected until the user confirms the timestamped finding.
- Approved videos are grouped under date headings such as `04.12.2026`, not separate date sub-tabs.
- Persist state across refresh in production; label demo data clearly in a static mockup.

## Layout
- Desktop: compact icon rail, main queue, right detail inspector.
- Top: status tabs, then search. The tabs are the pipeline map; do not add a separate numbered stepper or summary card that repeats the same stages. Make the tabs full-width, with a clear active state and counts.
- Rows: thumbnail, title, metadata, channel, quality, actions.
- On narrow screens, hide the inspector into a detail drawer and keep primary actions visible.
- Keep action hierarchy clear: `Дальше` is primary; `Дубль` and `Артефакт` are secondary danger actions.

## Future automation
A background worker can create `tasks`, search YouTube, prefilter candidates, and populate `new`. Anti-duplicate checking and final confirmation remain explicit human actions. Full artifact analysis runs only after the user confirms the link is new and worth continuing.
