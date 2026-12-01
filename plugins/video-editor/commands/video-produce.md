---
description: "Full local video pipeline: footage in, finished vertical video out"
argument-hint: "{brand-slug} {path-to-footage-or-project}"
---

# /video-editor:video-produce

Runs the full local video pipeline: transcribe, shot map, storyboard, EDL, rough cut, grade, kinetic captions, music and SFX, loudness, QA. Client review gates sit at exactly the taste decisions; everything else runs.

## Step 0: Prerequisite check (STOP conditions)

1. Read `~/.video-editor.json` on macOS or `%USERPROFILE%/.video-editor.json` on Windows. If it is missing, STOP and tell the user to run `/video-editor:video-setup`.
2. Use its values everywhere below: `configVersion`, `python`, `remotionDir`, `remotionBin`, `musicLibraryIndex`, `ffmpeg`, `ffprobe`, and `node` where present. All are absolute paths. Never use ambient `python3`, `node`, `npx`, or PATH lookups for production steps.
3. Read `version` from `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`. If it differs from the config's `runtimeVersion`, STOP and tell the user: "Plugin and runtime versions differ. Run /video-editor:video-setup to synchronize, then retry."
4. Note the host: macOS (zsh or bash) or Windows (Git Bash). Every command below is written once for both. The only platform branch in the whole pipeline is the Remotion launcher in Step 6, and it is driven by the config, not by a guess.

## Step 0a: Shell contract (read once, applies to every block below)

Config paths are absolute, forward-slash and stored unescaped, drive letter included: `C:/Users/Owner Name/video-editor/venv/Scripts/python.exe`. Git Bash accepts that spelling everywhere. The Bash tool keeps no variables between calls, so bind the paths at the start of each shell call that uses them, and `JOB='{project-id}'` in each block that uses `$JOB`. Use **single** quotes for literal values; an apostrophe in a path closes and reopens them (`'/Volumes/Client'\''s Drive/ffmpeg'`).

```bash
S="${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts"   # expansion: double quotes
P='{python from the config}'                             # pasted path: single quotes
FFMPEG='{ffmpeg}'
FFPROBE='{ffprobe}'
REMOTION_DIR='{remotionDir}'
REMOTION_BIN='{remotionBin}'
NODE='{node, or empty when the config has no node field}'
```

Then, in every block below:

- **Single-quote each substituted path, double-quote each variable:** `"$P" "$S/storyboard.py" '{project-dir}'`. Unquoted, a path with a space becomes two arguments; double-quoted, a literal `$` or backtick in it expands into something else.
- **Keep `--flag=value` whole:** `--props='C:/.../props.json'`.
- **Pass the configured binary to every helper call that touches media** — `--ffmpeg-cmd`/`--ffprobe-cmd` for `video_project.py`, `--ffmpeg`/`--ffprobe` for `transcribe.py` and `storyboard.py` — so nothing falls back to PATH on either host.
- **Never leave the shell in another directory.** The Bash tool keeps its working directory between calls, so put directory-sensitive work in a subshell: `( cd "$REMOTION_DIR" && ... )`.
- **`rm -rf` names exactly one explicit, non-empty, quoted directory** (Step 8), never a glob and never a parent.

## Step 1: Brief (ask, do not assume)

Brand, purpose (organic or paid), target placements and dimensions, duration target, speaker identity for the lower-third (confirmed name ONLY, never inferred), music intent, deadline. Ask for the ORIGINAL camera or phone export, not a WhatsApp or Messenger transfer; that one intake change outranks every processing step. If footage is a compressed proxy, say so in the deliverable manifest and proceed. Record the privacy classification and the allowed transcription method; local transcription is the default and nothing is uploaded without explicit authorization.

## Step 2: Core edit setup (video-editing skill)

Invoke the `video-editing` skill and follow its workflow with the configured tools:

```bash
"$P" "$S/video_project.py" init '{project-dir}' --client '{brand-slug}' --title '...' \
  --width W --height H --fps N
"$P" "$S/video_project.py" inventory '{project-dir}' --ffprobe-cmd "$FFPROBE"
"$P" "$S/transcribe.py" '{source}' '{project-dir}' --model medium --ffmpeg "$FFMPEG"
"$FFMPEG" -i '{src}' -vf "select='gt(scene,0.18)',metadata=print:file=-" -an -f null -  # shot map
```

Integrity gates (non-negotiable): re-transcribe the assembled cut later and diff against intent; audio-stream MD5 versus source for picture-only edits; treat approximation outputs (histogram maps, mid-range scene scores) as unconfirmed until frame-checked. Flag domain-suspect transcript words for the client regardless of confidence.

Use the client word list from the brief or profile, if supplied, by adding `--word-list 'PATH'` to each source, rough-cut, and finished-file transcription. Keep it local and put the most important names first.

## Step 3: Storyboard (CLIENT REVIEW GATE, before any EDL)

After transcribing and shot-mapping all sources, author the take-selection plan as a storyboard (see the skill's `references/storyboard-contract.md`): one beat per narrative moment with intent, VO text plus transcript anchor, picture plus timestamp, overlay plan, and every rejected take with a written reason.

```bash
"$P" "$S/storyboard.py" '{project-dir}' --ffmpeg "$FFMPEG" --ffprobe "$FFPROBE"  # storyboard.md plus a frame per beat
```

The client reviews and redlines the STORYBOARD (reorder beats, swap takes, change overlays). Apply the skill's b-roll rules here when choosing speaker shots and cutaways. This is the cheapest point to change anything. No EDL exists before this gate. Only after approval, author `edit/final-edit.json` with scene ids tracing 1:1 to approved beats. Plan changes mid-edit go storyboard-first.

## Step 4: EDL and rough cut

Stage the chosen b-roll under `source/` and add the cutaway timings to the EDL's optional `cutaways` array using the [EDL contract](../skills/video-editing/references/edl-contract.md#cutaways). `render` applies the picture replacements and converts tagged HLG footage before the grade.

Use the configured `ffprobe` with `--ffprobe-cmd` for each command below. Pass the configured `ffmpeg` with `--ffmpeg-cmd` to `render`, `verify`, and `review-frames`.

```bash
"$P" "$S/video_project.py" validate '{project-dir}/edit/final-edit.json' --ffprobe-cmd "$FFPROBE"
"$P" "$S/video_project.py" render '{project-dir}/edit/final-edit.json' --ffprobe-cmd "$FFPROBE" --ffmpeg-cmd "$FFMPEG"
"$P" "$S/video_project.py" verify '{project-dir}/edit/final-edit.json' --ffprobe-cmd "$FFPROBE" --ffmpeg-cmd "$FFMPEG"
"$P" "$S/video_project.py" review-frames '{project-dir}/edit/final-edit.json' --ffprobe-cmd "$FFPROBE" --ffmpeg-cmd "$FFMPEG"
```

These helpers build FFmpeg argument arrays and never invoke a shell, so a project path with a space, apostrophe or comma is safe once the arguments above are quoted.

Re-transcribe the verified rough cut, compare it with the approved storyboard text, and use the assembled picture for finishing.

## Step 5: Grade (CLIENT REVIEW GATE)

Probe the color profile first (never guess log versus Rec.709). Render 3 labeled still-pair previews (safe, punchy, stylized) at two timestamps; the client picks. Record the choice and the rejects in `grade/grade.json`.

## Step 6: Remotion staging and finishing pass

```bash
"$P" "$S/captions_pages.py" '{normalized-transcript}.json' '{pages.json}'
```

Page grouping is host-independent. The optional `--render-png` fallback (captions burned in without Remotion) draws with the system Arial Bold — macOS `Arial Bold.ttf`, Windows `%SystemRoot%/Fonts/arialbd.ttf`, normally `C:/Windows/Fonts/arialbd.ttf`. If it is absent the helper stops and names every path it tried: install Arial or finish the captions in Remotion.

Build the finishing props with output width, height and fps, pages, brand tokens (`accent`, `text`, `textSoft`, `background`), emphasis cues on word onsets, `lowerThird` (confirmed name only), and `endCard` (real logo asset only). When the brief or profile requests an intro, set `introCard` to `{ "logo": "jobs/{project-id}/logo.png", "seconds": 1.2 }` using the staged real logo. The intro overlays the opening picture for at most 1.5 seconds and retains the programme audio. Omit the prop for other edits.

Staging contract (the `video-finish` composition resolves media with `staticFile()`):

1. Create a collision-safe staging directory `{remotionDir}/public/jobs/{project-id}/` where `{project-id}` is the project's unique lowercase ID from `project.json`.
2. Copy the graded base video and optional logo into it. Never reference source media from the plugin cache or by absolute path in props.
3. Props use relative paths like `jobs/{project-id}/base-graded.mp4`.
4. Render stills FIRST, then motion, invoking the configured binary directly.

```bash
JOB='{project-id}'
STAGE="$REMOTION_DIR/public/jobs/$JOB"
mkdir -p "$STAGE"
cp '{graded-base-video}' "$STAGE/base-graded.mp4"
# When the brief has a logo:
cp '{logo asset}' "$STAGE/logo.png"
```

The launcher is the only place the hosts differ, and the config decides which it is: macOS keeps the `node_modules/.bin` shim in `remotionBin` and has no `node` field; Windows holds an absolute `node.exe` in `node` plus the absolute `@remotion/cli/remotion-cli.js` in `remotionBin`, because the `.bin` shim is a shell script Windows cannot execute. Build it as an array and expand it only as `"${R[@]}"`:

```bash
JOB='{project-id}'
R=("$REMOTION_BIN")
if [ -n "$NODE" ]; then R=("$NODE" "$REMOTION_BIN"); fi
( cd "$REMOTION_DIR" && "${R[@]}" still src/index.ts video-finish check.png \
    --frame=N --props='{absolute-props.json}' )
( cd "$REMOTION_DIR" && "${R[@]}" render src/index.ts video-finish "out/$JOB.mp4" \
    --codec=h264 --crf=18 --props='{absolute-props.json}' )
```

Give `--props` an absolute path, so it does not depend on the subshell's directory, and keep the `cd` inside the subshell: Remotion needs `remotionDir` as its working directory and the later steps must not inherit it.

Render comparison stills for the existing emphasis-style review and confirm captions remain visible during headlines. Apply the grade before overlays and build captions from the corrected transcript.

## Step 7: Music and SFX (CLIENT REVIEW GATE on the pick)

Read the library index at the configured `musicLibraryIndex` (a project-local index may override it only when the user explicitly supplies one). Filter by category, BPM, and length. Respect the index's `scope`: never use music whose license scope does not cover this project. Respect `platform_limits`. Suggest 2 or 3 candidates; the client picks.

If the index is empty, report its path and explain how to register licensed tracks using the [music library field guide](../templates/music-library/README.md) or use a client-supplied index. Proceed without a bed when there is no licensed selection.

Before fitting or looping the selected music bed, trim its leading silence into a local working copy. The command trims only the bed, preserving dialogue and picture sync.

```bash
"$FFMPEG" -i '{approved-bed}' -vn \
  -af "silenceremove=start_periods=1:start_threshold=-45dB:detection=peak" \
  -c:a pcm_s16le '{new-trimmed-bed.wav}'
```

Use the trimmed copy in the mix.

SFX sweetening: analyze the waveform (silencedetect plus per-second RMS) before cutting; trims peak at -6 dBFS. When downloading from third-party accounts, fetch 2 or 3 files per burst, never bulk.

## Step 8: Deliver

Mux audio with two-pass loudnorm to -14 LUFS and copy the video from Remotion with `-c:v copy`. Set true peak to -1.5 dBTP before AAC encoding and verify that it measures at or below -1.0 dBTP after encoding. Check dimensions, constant frame rate, duration, and loudness. Re-transcribe the finished file with the same client word list (if supplied) and compare it with the approved storyboard.

Audio continuity QA on every delivered file, and on every FFmpeg cut that feeds the composition, before you report delivery. Frame checks sample a few frames; this covers all of the audio, so a cut that lost its audio track cannot pass on its picture alone. List the planned silent windows (end card, dips to black, music-only beds) from the timeline before the scan, not after it.

Each FFmpeg cut clip covers one continuous span of one source, so check its transcript against that span:

```bash
"$P" "$S/av_qa.py" '{clip}.mp4' --expected-duration {clip-seconds} \
  --transcript '{clip-transcript}.json' --source-transcript '{source-normalized-transcript}.json' \
  --span {clip-start}-{clip-end} --report '{project-dir}/renders/reports/{clip-name}.av-qa.json' \
  --ffmpeg "$FFMPEG" --ffprobe "$FFPROBE"
```

The delivered file joins several clips, often from several sources, with retakes removed and beats reordered, so it has no single source span. Run it without `--source-transcript` and `--span`; its transcript is still checked for holes:

```bash
"$P" "$S/av_qa.py" '{render}.mp4' --planned-tail {end-card-seconds} --expected-duration {planned-seconds} \
  --transcript '{render-transcript}.json' --report '{project-dir}/renders/reports/{name}.av-qa.json' \
  --ffmpeg "$FFMPEG" --ffprobe "$FFPROBE"
```

Add `--planned START-END` for each other planned silence. Exit 1 is a hard fail: a missing audio stream, an unmapped silence, a stream length gap over 0.1 s, a duration more than 1 s off plan, a 2 s hole between words, or a run of source words missing from a clip's transcript. Exit 2 means a check could not run; fix the cause and re-run, never deliver on it. Report the silence list, the stream delta and the duration with numbers in the delivery message. Write the asset manifest (provenance chain, licenses, blockers) in `renders/reports/`. Report file paths, unresolved judgment calls, and each unused b-roll clip with its reason.

Mux and measure with `"$FFMPEG"` and `"$FFPROBE"`, quoting every path.

Cleanup: after verified delivery, remove only the explicit `{remotionDir}/public/jobs/{project-id}/` staging directory. On failure, report its exact path and clean it before a retry. Never recursively delete `public/` or `~/video-editor/`.

```bash
JOB='{project-id}'
case "${JOB:-}" in
  ''|*[!a-z0-9-]*) echo "Cleanup skipped: invalid project ID" ;;
  *)
    if [ -n "${REMOTION_DIR:-}" ] && [ -d "$REMOTION_DIR/public/jobs/$JOB" ]; then
      rm -rf -- "$REMOTION_DIR/public/jobs/$JOB"
    else
      echo "Cleanup skipped: $REMOTION_DIR/public/jobs/$JOB"
    fi
    ;;
esac
```

## Failure gates

Stop and report per the video-editing skill's gates. Additionally: no speaker name without client confirmation; no music outside the license scope of the configured library; compressed-proxy source ceiling always disclosed in the manifest.
