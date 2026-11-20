---
name: video-editing
description: Edit client video with Claude using transcript-first take selection, word-timestamped transcripts, a reasoned JSON edit decision list, FFmpeg picture cuts, Remotion graphics and captions, color and audio finishing, and technical verification. Use for multi-take interviews, rough cuts, social and paid video variants, motion graphics, captions, re-edits, platform exports, or any request to cut or finish video footage.
---

# Video Editing

This skill ships inside the video-editor plugin; `${CLAUDE_PLUGIN_ROOT}` is the plugin's install directory.

Turn raw footage into an inspectable, reproducible edit. Keep source media read-only. Make the edit decision list (EDL), cue sheet, grade, and render settings text artifacts that Claude can inspect, diff, validate, and rerun.

This workflow adapts the transcript-first pattern demonstrated in [How Fable Edited Its Own Video](https://thariqs.github.io/cc-video-editing-deck/).

## Non-negotiable rules

1. Never alter source files. Work only in the project `work/`, `edit/`, `graphics/`, and `renders/` directories.
2. Never upload client footage or audio to an external transcription or media service without explicit authorization. Default to local transcription, especially for medical, patient, employee, or unreleased material.
3. Never choose takes from filenames or take order alone. Read every transcript and record why each selected take won.
4. Treat `edit/final-edit.json` as the picture-edit source of truth. Do not hide timing decisions inside shell commands or a Remotion component.
5. Use FFmpeg for cuts, concatenation, media inspection, grade application, and delivery transforms. Use Remotion for programmed graphics, captions, motion, and format variants.
6. Make a low-cost rough cut before grading or graphics. Verify it before expensive renders.
7. Never guess a current Remotion API. Read the `remotion-best-practices` skill installed by `/video-editor:video-setup`, inspect the installed package version, then query Context7 for the exact API when writing or changing Remotion code.
8. Preserve meaning. Do not create deceptive sentence splices, alter a speaker's claim, or remove legally or medically necessary context.

## Tool policy

| Need | Primary tool | Rule |
|---|---|---|
| Source metadata | `ffprobe` | Inventory every source before selection |
| Word timestamps | Local Whisper or approved transcription provider | Normalize to the transcript contract |
| Picture edit | `ffmpeg` | Re-encode selected segments before concatenation for accurate cuts |
| Motion graphics and captions | Remotion | Drive components from props and transcript-timed cues |
| Remotion API help | Context7 | Resolve `Remotion`, then query `/remotion-dev/remotion` for the specific task |
| Visual review | Extracted frames plus proxy playback | Inspect cuts, safe zones, text, grade, and graphic timing |
| Final technical QA | `ffprobe` plus render report | Validate dimensions, FPS, duration, streams, codec, and output path |

If `ffmpeg` and `ffprobe` are not on `PATH`, point the helper at a project that already has a local Remotion installation:

```bash
--tool-root /path/to/remotion-project
```

The helper invokes that project's `node_modules/.bin/remotion` directly, so it cannot trigger an implicit package download. Explicit `--ffmpeg-cmd` and `--ffprobe-cmd` overrides are available for known tool wrappers. Do not install packages or upload media merely to satisfy tool discovery. Report the missing tool and the safe choices.

## Workflow

### 1. Establish the brief

Resolve these before editing:

- client and brand pack
- organic, paid, internal, or other purpose
- target placements and deliverables
- source directory and script or outline
- privacy classification and allowed transcription method
- required captions, graphics, music, CTA, disclaimers, and logos
- delivery dimensions, FPS, duration limits, codec, and review deadline

Use explicit dimensions from the current placement registry. Do not hardcode platform dimensions inside the edit or graphic component.

For editorial intent, fill [the video edit brief](references/video-edit-brief.md) alongside this logistics list.

### 2. Create the project and inventory sources

Read [references/workspace-contract.md](references/workspace-contract.md), then initialize:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/video_project.py init \
  /path/to/video-project \
  --client client-slug \
  --title "Project title" \
  --width 1920 --height 1080 --fps 24
```

Copy or link footage into `source/` without modifying the originals. Inventory it:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/video_project.py inventory \
  /path/to/video-project
```

Inspect resolution, FPS, duration, video codec, audio presence, and rotation before proposing cuts.

### 3. Transcribe every take

Produce one normalized transcript per source in `work/transcripts/`. Each transcript must include source-relative path, language, duration, full text, segments, and word-level `start` and `end` seconds.

Local default:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/transcribe.py \
  /path/to/source.mp4 /path/to/video-project --model medium
```

It decodes audio itself (system ffmpeg, or `--compositor` pointing at a Remotion compositor dir), so Whisper needs no PATH ffmpeg, and it writes both raw and normalized outputs per the contract.

If the brief or client profile provides a local word list, pass `--word-list PATH` when transcribing the source, rough cut, and finished file. Use one brand or product term per line with the highest-priority terms first. The prompt keeps the first complete terms that fit within 700 characters and skips blank lines and comments starting with `#`. Compare the finished-file transcript with the approved speech.

Read [references/transcript-contract.md](references/transcript-contract.md). Preserve the provider's confidence and raw output. Correct names in display text without shifting timestamps.

### 4. Select takes by scene

Group takes against the script or intended narrative. Score each candidate on:

- completeness and script fidelity
- factual and semantic accuracy
- delivery, energy, and naturalness
- filler words, false starts, and long pauses
- clean edit points and usable room tone
- visual or audio defects

Later takes are a useful prior, never an automatic winner. Record rejected candidates and the winning rationale in the EDL.

Before presenting take selection or the storyboard, run [the Step 4 craft checks](references/craft-doctrine.md#step-4-select-takes-by-scene).

Record take selection as a **storyboard** for owner review BEFORE authoring the EDL: read [references/storyboard-contract.md](references/storyboard-contract.md), author `work/storyboard/storyboard.json` (beat = intent + VO + anchor + picture + overlay plan + rejected candidates), then render it:

Use [the owner review gates](references/owner-review-gates.md) when presenting the storyboard and later approval artifacts.

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/storyboard.py /path/to/video-project
```

The owner redlines the storyboard, not a render. The EDL implements the approved storyboard, scene ids tracing 1:1.

For each beat, decide whether to show the speaker or a cutaway. Use a cutaway only when it shows exactly what the speaker is naming at that instant. Hold it for at least 1.5 seconds. Keep the source's own shot of the thing being described. Leave out atmospheric clips and anything that could mislead the viewer about the spoken claim. There is no quota. Keep track of unused clips and their reasons for the handoff.

### 5. Author and validate the EDL

For music-driven edits (cuts on the beat, music replacement, beat-flashed b-roll), read [references/beat-locked-recuts.md](references/beat-locked-recuts.md) BEFORE placing cut points: anchor to `scripts/boom_map.py` loudness attacks (never spectral novelty or a BPM grid), land every visible cut 0-30ms before the attack, and verify the delivered render with `scripts/verify_beat_sync.py` after every rebuild.

Read [references/edl-contract.md](references/edl-contract.md) and edit `edit/final-edit.json`. Keep graphics cues in the same artifact, but do not add them until the rough cut timings are stable.

Before presenting the EDL, run [the Step 5 craft checks](references/craft-doctrine.md#step-5-author-and-validate-the-edl).

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/video_project.py validate \
  /path/to/video-project/edit/final-edit.json
```

Validation must pass before rendering. It checks paths, IDs, required rationale, time ranges, source duration, output settings, and cue bounds.

### 6. Render and verify the rough cut

Stage approved cutaway clips under `source/` and add them to the EDL's optional [`cutaways` array](references/edl-contract.md#cutaways). The renderer replaces picture during those windows and keeps the assembled audio. It converts tagged HLG footage to Rec.709 before grading and graphics.

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/video_project.py render \
  /path/to/video-project/edit/final-edit.json

python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/video_project.py verify \
  /path/to/video-project/edit/final-edit.json

python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/video_project.py review-frames \
  /path/to/video-project/edit/final-edit.json
```

Before presenting the rough cut, run [the Step 6 craft checks](references/craft-doctrine.md#step-6-render-and-verify-the-rough-cut).

Watch the proxy and inspect the boundary frames. For spoken content, transcribe the assembled rough cut again and compare it with the intended script. Check for missing words, repeated words, accidental gaps, clipped breaths, deceptive joins, and unwanted filler.

Do not start detailed graphics until picture lock unless the user explicitly accepts rework.

### 7. Grade the locked picture

Confirm the camera color profile before applying a transform. Never guess Log-to-Rec.709 conversion. Create a small set of labeled still or short-motion previews, let the user choose when taste is material, then record the chosen LUT and adjustments in the project.

Grade the base picture before adding brand graphics so the LUT does not recolor logos, type, or UI elements.

### 8. Build transcript-timed Remotion graphics

Read [references/remotion-graphics.md](references/remotion-graphics.md) and the relevant rules in the official `remotion-best-practices` skill that `/video-editor:video-setup` installs (`npx skills add remotion-dev/skills`); the setup report records its install path. That skill is not bundled here for license reasons, so treat it as optional: if it is absent, fall back to this reference plus Context7. Use Context7 when an API, package, renderer option, or version behavior is not already proven locally.

Before presenting graphics or captions, run [the Step 8 craft checks](references/craft-doctrine.md#step-8-build-graphics-and-captions).

Required architecture:

- one Zod schema for external props
- `calculateMetadata` for duration, dimensions, FPS, output name, and effective props
- the graded picture cut as the base `<Video>`
- cue-sheet overlays rendered through premounted `<Sequence>` components
- shared timing tokens for reveal, stagger, overlay in/out, and emphasis
- client brand tokens and placement safe zones passed as data
- captions represented with the Remotion `Caption` type
- `fitText` or measured overflow checks for variable copy

Find cue times from transcript word timestamps. Do not manually eyeball a timeline when a spoken phrase exists in the transcript.

Caption pages come from the transcript, not by hand:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/captions_pages.py \
  work/transcripts/normalized/<stem>.json pages.json
```

A ready finishing composition exists in the Remotion runtime installed by `/video-editor:video-setup` (the `remotionDir` recorded in `~/.video-editor.json`; composition id `video-finish`). It renders word-highlight captions, emphasis headlines (chip, editorial, or impact), optional lower-third and intro or end cards, and a progress bar over the base video. Set the output dimensions in the props so graphics size automatically. Keep captions readable through emphasis windows by placing the headline and captions in separate screen areas. `captions_pages.py --render-png` is the Pillow and FFmpeg overlay fallback when Remotion is unavailable.

Leave the intro card off unless the brief or client profile requests one. Set `introCard.logo` to the client's staged logo path and optionally set `introCard.seconds` (default 1.2 seconds, maximum 1.5). It starts over the opening picture and carries the programme audio through.

### 9. Render in quality tiers

Render in this order:

1. stills for first, last, representative, and graphic-critical frames
2. low-resolution motion proxy
3. full-resolution final
4. requested platform variants from the same composition and creative spec

Bundle Remotion once and reuse it for variants. Pass the same validated input props to `selectComposition` and `renderMedia`.

### 10. Final QA and handoff

Read [references/review-checklist.md](references/review-checklist.md). Produce:

- final video files
- `final-edit.json`
- normalized transcripts and raw provider outputs
- source inventory
- render verification report
- review frames
- chosen grade or LUT reference
- Remotion source and input props
- asset manifest with client, purpose, placement, dimensions, FPS, duration, codec, and provenance
- each unused b-roll clip and the reason it was left out

Report the full output paths and any unresolved editorial judgment. Never describe a render as verified unless the checks actually ran.

## Failure gates

Stop the affected stage and report the evidence when:

- a source is unreadable, truncated, or missing audio
- transcription cannot be performed within the approved privacy boundary
- the EDL would change the speaker's meaning
- required camera color profile or brand assets are unknown
- a cut exceeds its source duration or a cue exceeds the edit duration
- Remotion code and installed package behavior conflict
- visual or technical QA fails

Continue independent safe work when one output variant fails; do not discard verified artifacts.
