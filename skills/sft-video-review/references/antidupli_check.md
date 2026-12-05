# Anti-duplicate check workflow

Service: `https://antidupli-check.netlify.app/`

## Project mapping
- `81` / `81_new` — channels.
- `82` — Physics video.
- `83` — Auto video.
- `84` — Technical processes video.
- `86` / `87` — SFT YouTube + Vimeo. Use this for YouTube candidate checks.
- `88` / `89` — SFT VK.

## Correct order
1. Assistant publishes preliminary candidate links only after fast metadata and visible-exclusion checks.
2. User opens the candidate and decides whether it is worth continuing.
3. User checks the candidate in the anti-duplicate service.
4. If it is a duplicate, reject it immediately and return to search.
5. If it is new, user sends the link back for the full technical review.
6. Assistant reports suspected artifacts with timestamps; user confirms or rejects them at those moments.
7. Only a candidate confirmed by the user belongs to the working set.

Do not perform a full artifact analysis before the anti-duplicate check: it wastes the user's time and model tokens on links that may already be in the database.

## Operating rules
- Check and add are separate actions. Checking is read-only; adding to the database writes a record and requires the assessor's full name.
- Never add a candidate to the anti-duplicate database without explicit user confirmation.
- Select the correct project before checking. A URL can be reported as new in one project and duplicate in another.
- Normalize the URL before checking: remove playlist parameters and timestamps, keep `https://www.youtube.com/watch?v=...` or the canonical VK video URL.
- The service keeps a local history in the browser. Do not rely on it as the shared database; the Supabase result is authoritative.

## Expected results
- `Дубль - уже есть в базе (<project>)` — reject.
- `Новое - в базе нет (<project>)` — continue to full review.
- Error or timeout — report it and retry; do not treat an error as proof that the video is new.
