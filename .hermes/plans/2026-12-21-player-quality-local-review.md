# KADR Player Quality + Local Block Review

**Goal:** Keep both existing player experiences, add usable quality/fullscreen/close controls, and make block review reuse the downloaded direct media file.

**Architecture:** Normalize downloaded media into a browser-playable MP4 without quality loss when remuxing is possible. Add on-demand lower-resolution playback renditions, while the original remains the default maximum-quality source. For downloaded/local files, derive review duration with ffprobe and extract review segments from the local file; keep the existing YouTube remote-fragment path unchanged.

**Tasks:**
1. Inspect the real downloaded MKV and confirm codec/container compatibility; add a safe remux/transcode path and tests.
2. Update ReviewManager to use the candidate's downloaded/local file for duration and segment extraction, with a real local-file integration test and no `yt-dlp` calls in that path.
3. Add a full-player quality API with original + on-demand lower-resolution variants, safe cache keys, and endpoint tests.
4. Wire quality selectors into both players; keep original/max selected by default and preserve playback position/state on switch.
5. Add visible close button and fix modal header; add native fullscreen control to the block-review player.
6. Make the image-enhance toggle persist across segment changes and clearly indicate its on/off state.
7. Run full pytest, Ruff, Node check, browser verification, restart KADR, and verify `/api/health`.
