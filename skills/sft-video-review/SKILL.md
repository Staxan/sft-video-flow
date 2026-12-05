---
name: sft-video-review
description: Use when reviewing SFT footage for sound and artifacts.
version: 1.1.0
author: Mira
license: Internal
metadata:
  hermes:
    tags: [video, sft, quality-review, sound, artifacts]
    related_skills: [video-block-qa]
---

# SFT review: quality, sound, and artifacts

## Authority and precedence
The current exam instruction is the **primary authoritative document** for SFT collection and review. If any earlier instruction, reference, example interpretation, corner-case note, or remembered rule conflicts with it, follow the exam instruction. The later `Вопросы по проекту` and `Как быстро найти качественное видео` documents remain supporting operational material only where they do not conflict with the exam instruction.

## When to Use
Load this skill whenever selecting, reviewing, accepting, or rejecting video footage for the SFT project. It is the newer and more complete workflow than `video-block-qa`; where rules conflict, follow this skill and the attached original instruction.

## Workflow
- Work manually on a computer or laptop. Never collect links from a phone or tablet.
- Use VK Video or YouTube only. When a VPN is used, choose the United Kingdom.
- Prefer the maximum available quality, but 8K is not required; use 4K when available, otherwise 1080p.
- Minimum resolution: 1080p.
- Collect no more than 10 videos from one channel for the current assisted-search workflow. More than 10 is allowed only if the user explicitly changes the rule; keep the current assistant-assisted batch conservative because the user performs the final manual review.
- Watch long videos in segments roughly every five minutes. Accept when at least 8 of 10 checked segments pass Stage 1, i.e. about 80% is usable.
- Inspect high-risk textures (sky, water, solid objects/walls, black or red clothing, skin, fur, gradients, shadows, clay and similar surfaces) at 0.25× in several places for 5–10 seconds. Do not slow the entire video down.
- Return normalized links only:
  - `https://vkvideo.ru/video-214322196_456239658`
  - `https://www.youtube.com/watch?v=hole0OlGR5k`
  Remove playlist and timestamp parts. Reject platform-hosted mirrors, VK Clips, and YouTube Shorts.

## Sound rules
- Prefer clear natural target sounds produced by visible animated or inanimate objects.
- The target sound source should be visible, and loudness should match the apparent filming distance. Zoom does not change the expected sound distance.
- Music or off-screen voice is allowed if it does not mask the target sound.
- Music/off-screen voice without a target sound is allowed for aerial footage where the camera would realistically hear nothing, silent objects, interiors, and exceptionally rare valuable shots.
- In long videos, introductory voiceover/music may cover target sound for no more than 5% of the total runtime.
- Slow motion with unslowed audio is an error.
- Reject loud background masking the target; synthetic/robotic speech; clipped or distorted audio; underwater/metal/floating background sound; low-quality hiss/hum; lip-sync mismatch; echo/duplicate audio; dubbing mismatch.
- Favor diverse target sounds, speech, emotions, intonation, languages, everyday actions, and interactions with objects or instruments.

## Hard exclusions
- AI-generated or AI-edited video; known AI voiceover; talking heads, interviews, podcasts, or microphone close-ups; visible interface, screen recordings, streams, game/movie demonstrations, or live broadcasts; VFX/watermark/overlaid text; fractals or incomprehensible action; cooking in the “food preparation” category; obvious anatomy errors; dance videos without target dance sounds; one repeated action lasting over 15 minutes; videos under 5 seconds; full-length films (except compliant clips/trailers); below 1080p.
- Peppa Pig from any platform/language; the channel “Жизнь в деревне” and similar repetitive village channels; outdoor cooking/grilling/camping; all feeders and feeding scenes with any animals; birds generally, except birds in flight; squirrel feeding footage.

## Critical artifacts
Treat the video as broken if a critical artifact occurs, except when it occupies less than 20% of total runtime and the stated exception/checklist permits acceptance. Critical examples: watermarks, banners, plates, subtitles or artificial overlays; collage of simultaneous independent videos; diagonal/gradient/vignette borders; incomprehensible action; severe amateur shake; frequent cuts/double exposures under five seconds apart; visible large-pixel blocking, posterization, chromatic aberration, color breakup, or pixel grid; full-frame blur/defocus over one second; unreadable color; AI video; old-film effect; overexposure over 20%; more than 50% darkness without visible night evidence; strobing/jerky undersampled motion below 24 fps; distorted aspect ratio; compression trails/halos/background sharpness changes/previous-frame ghosting; slideshow; cut-out object pasted onto a new background.

A visible watermark, title, date, or graphic overlay is critical regardless of duration unless the original instruction explicitly classifies it as acceptable. Do not infer that brief text is acceptable without applying the current checklist.

## Blocking checklist
Blocks on the main object or an object it interacts with are immediately against acceptance, except the project’s 20/80 rule allows blocks on the main object totaling up to 20% of the runtime to be skipped. Therefore, when a reviewer reports blocks on the main object, the temporal share must be estimated before acceptance; without that estimate, report the defect and mark duration as unverified rather than assuming it is minor.
For blocks away from the main object, score:
1. Central = against; corners = for.
2. Strong color/tone contrast = against; blends in = for.
3. Over 5% of frame = against; under = for.
4. Present throughout = against; appears/disappears = for.
5. Immediately obvious = against; not noticed at first = for.
Three “against” means reject; one or two means accept. Block size itself does not matter.

Do not confuse **area** with **duration**: the 5% criterion is the defective area in a frame, while the 20/80 exception concerns how long the defect is present across the runtime. A tiny but persistent patch on a face can still matter; a large patch present briefly must be evaluated against the runtime rule.

## Complexity, blur, and foreground
- Low complexity: reject if more than 50% of the frame is flat, empty, monochrome, or strongly blurred into featureless monotony. Exactly 50/50 favors acceptance. Judge continuously, not only from paused frames.
- Count empty regions together, not only one wall or background patch. A non-monotone background split into two or three color/detail zones is acceptable only when no single empty zone or their combined empty area exceeds 50%; a large flat wall plus a large blurred region can together exceed the threshold.
- Partial local blur is acceptable if it is a matte-glass blur, not pixel blur, is not foreground, and creates no other critical artifact.
- Foreground artifact: reject if it obscures the main object, looks abstract, occupies over 20%, becomes a thick transparent band, or remains over 1–2 seconds. If undecided, accept.
- Night scenes are judged by the darkness rule rather than the blur-complexity rule, but must visibly appear to be night.

## Review procedure and evidence discipline
1. Establish the visible category, sound target, resolution, overlays, and animation/audio type.
2. Check hard exclusions before judging minor quality: AI provenance, talking-head/interface exclusions, duration, resolution, and stop-list content.
3. Inspect the reported high-risk textures at 0.25× in several places; do not generalize from a thumbnail or one paused frame.
4. Evaluate sound independently: whether the target sound is audible and matches the apparent distance, whether the visible source or action matches the audio, and whether mouth articulation matches sung/spoken audio.
5. Apply the artifact checklist only to defects actually observed. When the user supplies a description but full playback is unavailable, separate **confirmed defects** from **possible defects** and state any assumption that determines the verdict.
6. Treat a screenshot as evidence of what is visible in that compressed image, not proof that the source video is clean. A downscaled JPEG screenshot can hide subtle blocks on faces or fine textures; say “no obvious blockiness is visible in this screenshot,” never “the video has no blockiness,” unless the source was inspected at native resolution.
7. If the user explicitly reports a defect seen on the source video, preserve that observation even when a thumbnail looks clean; ask for a timestamp/frame only if the exact location is needed for calibration.

For visual diagnostics, edge cases, and a reproducible screenshot/video workflow, read `references/visual_artifact_diagnostics.md`.

Never infer the `ИИ` code solely from 3D rendering, a modern look, anthropomorphic characters, or the phrase «новая технология». Use `ИИ` only when there is explicit provenance (description, metadata, platform disclosure) or unmistakable generative-video evidence. If AI provenance is suspected but not confirmed, do not present it as a confirmed critical defect.

For 3D animation, do not classify an intentionally anthropomorphic animal as an anatomical error merely because it stands upright. Apply the anatomy rule when the character is supposed to represent a real species; fictional or stylized beings are judged by visual quality unless prior approval is required.

## Verdict format
When the user asks whether footage fits, begin with exactly **«Да, подходит»** or **«Нет, не подходит»**. Then give the decisive reasons in priority order: hard exclusion, sound/articulation, critical artifact, category/content rule. Add the project rejection code only when the corresponding defect is actually supported; do not invent a second code from a vague description. Keep the explanation brief and use short dashes `-` rather than long typographic dashes when the user requests them. Do not introduce unverified claims.

When the user asks only for the verdict or says the answer is time-limited, return the verdict plus the shortest sufficient reason. Do not pad with general caveats or repeat the checklist.

## Animation
- Require aesthetically harmonious, appealing, detailed animation with correct anatomy and coherent style/background.
- Reject flat 2D graphics, violence/harmful behavior, collage-like style mixing, anatomy errors, and technical artifacts.
- Original audio or high-quality lipsync only; talking animals are allowed; articulation must match audio.
- For characters visibly singing: acceptable only when the mouth movement matches the sung target audio and the music does not mask the voice. If the characters merely open their mouths without matching the words, or the target voice is replaced by background music, treat it as a sound/articulation error.
- Realistic-looking animals must match real size/anatomy. Fictional beings are judged on aesthetics and may be accepted if previously agreed.
- Abstract animation has no recognizable setting; music or other target sound is allowed, but no silence.
- Cooking can be collected in animation.

## Minor artifacts
Usually acceptable when no other critical artifact exists: grain, noise, fine pixelation, mild mushiness or weak stepping, simultaneous independent clips/collage, appropriate smooth time-lapse, natural or screen flicker, lens flare, local blur, ghosting/edge flicker, partial focus loss under one second, direct straight uniform borders, light camera shake, mild strobing, smooth slow motion, living paintings/photos not made with AI, natural pixel textures in real objects/screens, minimum movement with some change.

## Rejection reason codes
`ИИ`, `РАЗРЕШ`, `ПКС`, `БЛОКИ`, `ПСТ`, `НК`, `ВМ`, `АПП`, `ХА`, `НР`.

## Assisted search and handoff workflow
1. The user and assistant jointly define category, key phrases, search languages, and requested batch size.
2. Search YouTube for ordinary videos, excluding Shorts and live streams.
3. Collect no more than 10 candidates from one channel.
4. Check metadata, description, thumbnail/preview, available resolution, duration, channel, and obvious hard exclusions. Do not perform a full artifact review at this stage.
5. Where the video can be accessed, perform only a preliminary check for: watermark, overlay/logo/plates, embedded text, subtitles/titles, dubbing/autodubbing, lip-sync mismatch when audible/visible, and explicit or unmistakable AI-generation markers.
6. Send the preliminary candidate links to the user in chat. Clearly label them as preliminary candidates, not accepted SFT links.
7. The user opens each link and makes a lightweight manual decision: continue with this candidate or reject it. The user does not yet need to inspect blocking or every artifact.
8. The user checks the continuing candidate in the anti-duplicate service. If it is new, the user sends that link back to the assistant for the full technical review.
9. The assistant performs the full review available programmatically and visually: blocking, pixelation, posterization, chromatic aberration, complexity, foreground artifacts, blur/focus, exposure, cuts, motion/FPS, audio target/background balance, and other relevant checklist items.
10. Send a full report with specific timestamps for every suspected artifact. If artifacts are found, the user checks those exact moments. Confirmed defects lead to searching for another video; unconfirmed suspicions are not treated as confirmed defects. Only videos that pass the user's review proceed to work.

This staged order deliberately avoids spending time and tokens on full technical analysis before the anti-duplicate check.

## Search workflow
- Orient first on the project category/priority file; do not limit the search to one category. If nothing suitable is found within five minutes, switch category.
- Build specific searches, use associations and subcategories suggested by an AI assistant, search in different languages, and reuse complete titles from found videos or stock sites as new queries.
- On YouTube immediately apply: videos only (exclude Shorts/live), 4K filter, suitable duration, and preferably recent uploads.
- Quickly reject via the timeline: over 20% subtitles is a reason not to watch; for very long videos, if the shot does not change, skip. If the first two channel videos show watermarks, assume the channel is a watermark channel and check other videos through previews.
- For 4K availability, 1440p inspection is allowed; 8K inspection is unnecessary.

## Corner cases
- Underwater sound is allowed only in actual underwater footage.
- Straight, non-gradient perimeter borders of any width are acceptable, though very wide box-like borders are strongly discouraged; collages without problematic frames are acceptable.
- Singing to music is acceptable if lip-sync matches, music does not mask the voice, and there is real visual activity rather than a static talking head.
- Screen recording is judged by visible recording evidence/UI. Game recordings with visible UI are generally excluded; in minimal quantities, only fantastical or otherwise impossible-to-shoot content of exceptional visual quality may be considered.
- Profanity is allowed; censorship applies only to explicit genital content. Meat/fish preparation is allowed incidentally but should not be deliberately targeted.
- Masks are allowed; visible facial movement must support that speech comes from the subject.
- Dance clips require audible movement sounds (footsteps, claps); background music cannot mask them.
- Fictional-language dialogue is allowed.

## Reference files
- `references/original_instruction.txt` — complete original project instruction.
- `references/fast_video_search.md` — search and rapid triage workflow.
- `references/project_corner_cases.md` — approved corner-case rulings.
- `references/exam_primary_instruction.txt` — authoritative exam instruction; highest precedence.
- `references/antidupli_check.md` — anti-duplicate service projects, URL handling and approved stage order.
- `references/review_dashboard_spec.md` — dashboard statuses, tabs, fields and interaction rules.
