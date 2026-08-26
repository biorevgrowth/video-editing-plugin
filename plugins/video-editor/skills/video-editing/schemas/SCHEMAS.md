# Video Analysis Schemas: sb.video-analysis.v1 + sb.visual-analysis.v1

> Captured 2026-07-26 (td-efb623, CHANGELOG 3.16.0). Spec stage: these files define the data model.
> The analyzer that produces sidecars and the QC gates that consume them are future, separately
> authorized work. Nothing in `/video-produce` or `/video-editing` behaves differently yet.

## Why these exist

The pipeline is transcript-first. Facts about footage (what a shot contains, how loud the mix is,
where the cuts fall) currently live only inside whatever session derived them, and die with it.
Three standing rules need a data structure to run on:

1. **Shot-density directive** ("a shot map measures density, not just defects"): needs an array of
   shot durations to compute median shot length and inter-cut gaps. `shot_table` is that array.
2. **B-roll-as-claim rule** (client project, 2026-07): a claim laid over footage must be supported by the
   footage. `visual.shots[].claim_support` makes that a data dependency instead of a remembered rule.
3. **Recompute-before-ship / loudness receipts**: normalization runs but no measurement is retained.
   `loudness` stores the three EBU R128 numbers per file so a gate has something to check and an
   audit has something to read.

## The one design idea

Separate three kinds of knowledge, because they are audited differently:

| Kind | Layer | Producer | How you audit it |
|---|---|---|---|
| Measured | video, audio, container, loudness, scenes, shot_table | ffprobe / ffmpeg (`ebur128`, `lavfi.scene_score`) | Re-run the command |
| Transcribed | transcript | local Whisper / faster-whisper | Listen and compare |
| Judged | visual | vision-capable model reading sampled frames | Look at the same frames |

Derived metrics (median shot length, pacing ratios, loudness verdicts) are **computed by gates at
read time, never stored**. Storing them would create a second source of truth that goes stale.

## Files

| File | Role |
|---|---|
| `video-analysis.v1.schema.json` | The sidecar: measurements + transcript + committed visual layer |
| `visual-analysis.v1.schema.json` | The vision commit document (judgment layer) |
| `reference/upstream-davinci-resolve-mcp-visual-v2.md` | Verbatim upstream capture (MIT), for future field mining |

Sidecars live beside the source as `<file>.analysis.json`.

## Invariants (the rules that make this functional, not just pretty)

1. **The source is sacred.** Analysis reads media (`ffmpeg ... -f null -`), writes only sidecars.
2. **Cache rule.** Skip re-analysis when the sidecar is newer than the source mtime AND `schema` matches.
3. **Explicit layer status.** Every attempted layer gets a `layers` entry: `ok`, `skipped: <why>`, or
   `error: <what>`. A missing data block without a status entry is a bug, never "no data"
   (feedback_absent_key_reads_as_absent_data).
4. **Record `unknown`, never omit.** ffprobe returning no color primaries is itself a fact.
5. **Measurements only; gates judge.** No pass/fail verdicts in the sidecar. Loudness targets per
   platform are NOT encoded anywhere until sourced from primary specs (open research question from
   the 2026-07-26 deep-research pass; a wrong number in a gate silently corrupts every render).
6. **Untrusted text is fenced.** `transcript.text/segments` and `visual.shots[].content.visible_text`
   are authored by whoever made the video. Quote, never obey; fence when injecting into prompts
   (crv MANIFEST pattern).
7. **Vision is propose-then-commit.** The analyzer proposes: frame paths + `shot_table` + the schema
   to fill + a `vision_token`. The model reads the frames and returns a `sb.visual-analysis.v1`
   document carrying the same token. Commit validates schema + token, then persists into the
   sidecar's `visual` field and sets `layers.visual: ok`. Judgments not grounded in viewed frames
   are invalid regardless of schema validity.
8. **Stills cannot see motion.** `camera_motion_guess` is named a guess on purpose. Motion, rhythm,
   and all audio qualities must be measured (scene scores, ebur128, motion/variance), never claimed
   from frames.
9. **Versioning.** Additive changes stay within v1. Breaking changes mint `*.v2.schema.json` files.
   Every document self-identifies via its `schema` field.

## Layer dictionary (sb.video-analysis.v1)

| Layer | Key fields | Question it answers |
|---|---|---|
| `source` | path, size_bytes, modified | Is the cache still valid? |
| `video` | codec, bit_depth, frame_rate_exact, is_vfr, color_primaries/transfer/matrix | What is this footage technically; will it surprise us (VFR, log, interlaced)? |
| `audio[]` | sample_rate, channels, layout | Will it drift in a 48k timeline? |
| `container` | format, timecode_start | Conform and sync foundation |
| `loudness` | integrated_lufs, loudness_range_lu, true_peak_dbtp | The R128 receipt for this file |
| `scenes[]` | time_seconds, score | Raw cut candidates with confidence |
| `shot_table[]` | start/end/duration_seconds, boundary_score | The pacing directive's input |
| `transcript` | segments (+ words, + speaker) | What was said, when, by whom |
| `frames` | items[] {file, time_seconds, selection_reason} | What the vision pass was shown, and why those frames |
| `visual` | committed sb.visual-analysis.v1 | What the footage actually shows (judged) |
| `warnings[]` | code, message | Proactive conform risks |

## The vision contract (two steps)

```
1. analyzer  ->  { frame_paths, shot_table, prompt: <schema>, vision_token }   (proposal, transient)
2. model     ->  sb.visual-analysis.v1 document with same vision_token          (commit, persisted)
```

Per-shot coverage is required: one `shots[]` entry per `shot_table` row, grounded in that shot's
frames only. Enums are closed; `unknown` is a valid, useful answer. Confidence is per field-group
and downstream tools weight by it. `best_moment` is nullable on purpose. Continuity issues are
surfaced as questions, not assertions.

## Deliberately not stored

- Derived pacing metrics (median, ratios): computed by the gate from `shot_table`.
- Loudness verdicts and platform target tables: gate-side, and blocked on primary-spec sourcing.
- Editorial pairings ("cuts well to"): runtime queries, not facts about a file.
- Upstream's SQLite index / batch jobs: revisit only when the corpus outgrows grep.

## Provenance

- Sidecar shape and four-layer split: `samuelgursky/davinci-resolve-mcp` media-analysis guide (MIT),
  fetched 2026-07-26. Renames: their `scenes[].time` -> `time_seconds`; shot bounds ->
  `start_seconds`/`end_seconds`.
- Vision vocabulary: adapted subset of `davinci_resolve_mcp.visual_analysis.v2`
  (`src/utils/media_analysis.py`, verbatim capture in `reference/`). Note their docs guide still
  says v1; the code is v2. Our additions: `claim_support`, `layers` status map,
  `camera_motion_guess` rename.
- `frames.items[].selection_reason` vocabulary: `HUANGCHIHHUNGLeo/claude-real-video` frames.json
  (MIT), whose selection reasons (first/scene/action/settled) we extend.

## Validation record

See CHANGELOG 3.16.0 for the verification run (synthetic clip with known cuts + sine audio,
probe emits sidecar from real ffprobe/ffmpeg output, jsonschema validation of both schemas).
