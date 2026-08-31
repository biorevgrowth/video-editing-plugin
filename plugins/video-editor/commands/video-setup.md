---
description: "One-command environment setup and runtime sync for the video-editor plugin"
---

# /video-editor:video-setup

Idempotent environment setup. Run once after installing the plugin and again after every plugin update. Ask the user before every installation and every model download. Never claim PASS for a component without running its check in this session.

Supported host in v1: macOS. Detect the platform FIRST. On any other platform, stop with an unsupported-host report; do not attempt Linux or Windows package commands.

Work through the components in order. Record every resolved value for the final config write.

## 1. ffmpeg and ffprobe

Run `ffmpeg -version` and `ffprobe -version`; resolve absolute paths with `command -v`. If missing: offer Homebrew (install Homebrew first if absent) and `brew install ffmpeg`

## 2. Python environment (isolated, pinned)

Require Python 3.10 or newer. Create or reuse the virtual environment at `~/video-editor/venv`:

```bash
python3 -m venv ~/video-editor/venv
~/video-editor/venv/bin/python -m pip install -r "${CLAUDE_PLUGIN_ROOT}/requirements.txt"
```

Never use `pip install --user` and never configure ambient Python for production commands. The venv's absolute python path becomes the config's `python` value.

## 3. Whisper model and known-speech verification

The pipeline uses the `medium` Whisper model by default (about 1.5 GB download, cached in `~/.cache/whisper/`). State the size, ask, then prefetch and verify end to end by transcribing the bundled fixture:

```bash
~/video-editor/venv/bin/python -c "
import whisper
m = whisper.load_model('medium')
r = m.transcribe('${CLAUDE_PLUGIN_ROOT}/templates/fixtures/known-speech.wav')
print(r['text'].strip())"
```

PASS only if the output matches the expected phrase in `THIRD_PARTY_NOTICES.md`: "The quick brown fox jumps over the lazy dog." (punctuation and case may vary; the words must match). An import-only check is not a PASS.

## 4. Node

Require Node 18 or newer; resolve its absolute path. If missing: offer `brew install node`

## 5. Official Remotion best-practices skill

This plugin does not bundle the Remotion skill for license reasons. With the user's approval run the official installer:

```bash
npx skills add remotion-dev/skills
```

Choose the user-level / Claude Code target when the installer prompts. Afterward verify the `remotion-best-practices` skill is discoverable (list the install location) and record that path in the report. If the installer fails, mark this component FAIL with the manual fallback (run the same command later); do not block the rest of setup.

## 6. Versioned Remotion runtime (atomic build and swap)

1. Read `version` from `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`; call it `pluginVersion`.
2. Create a fresh temporary build directory `~/video-editor/.runtime-build-{pluginVersion}/` (delete it first if it exists; it must start empty). Never copy into an existing directory.
3. Copy the contents of `${CLAUDE_PLUGIN_ROOT}/templates/remotion-finish/` into it and run `npm ci` there (the committed lockfile makes this reproducible; no implicit downloads beyond it).
4. Smoke test inside the build directory: stage color bars, render a still, inspect it, then clean the staged media:

```bash
mkdir -p public/jobs/setup-smoke
ffmpeg -y -f lavfi -i "color=c=0x1a2633:s=576x1024:d=10:r=30" \
       -f lavfi -i "sine=frequency=220:duration=10" \
       -c:v libx264 -pix_fmt yuv420p -c:a aac public/jobs/setup-smoke/base.mp4
node_modules/.bin/remotion still src/index.ts video-finish check.png --frame=45 \
  --props=fixtures/smoke-props.json
```

Read `check.png`: captions must be visible over the color base with no crash frame. Then remove `public/jobs/setup-smoke/` and `check.png`.

5. Only after PASS: rotate the old runtime out, then move the tested build in.

```bash
STAMP=$(date +%Y%m%d-%H%M%S)
BACKUP=~/video-editor/remotion-finish.backup-$STAMP
N=2; while [ -e "$BACKUP" ]; do BACKUP=~/video-editor/remotion-finish.backup-$STAMP-$N; N=$((N+1)); done
[ -e ~/video-editor/remotion-finish ] && mv ~/video-editor/remotion-finish "$BACKUP"
mv ~/video-editor/.runtime-build-{pluginVersion} ~/video-editor/remotion-finish
```

The backup path must be second-resolution and must not already exist. A date-only path collides on a same-day rerun, and `mv` then moves the runtime *inside* the existing backup instead of beside it: the first rerun nests silently and the next one fails with `Directory not empty`. Assert the destination is free before every move, and never move into a path that exists. On failure, leave the old runtime untouched and remove only the temporary build directory.

## 7. Persistent music library

Create `~/video-editor/music-library/` if absent. Copy `${CLAUDE_PLUGIN_ROOT}/templates/music-library/library-index.json` and its `README.md` there ONLY when `library-index.json` does not already exist. Never overwrite an existing index, tracks, or license files during setup or update.

## 8. Atomic config write

Write the config to a temporary file, validate it as JSON, then rename it to `~/.video-editor.json`. All paths absolute; no `~` and no shell command strings. Assert that `remotionBin` exists and is executable before writing.

```json
{
  "configVersion": 1,
  "pluginVersion": "{pluginVersion}",
  "runtimeVersion": "{pluginVersion}",
  "python": "/absolute/path/video-editor/venv/bin/python",
  "remotionDir": "/absolute/path/video-editor/remotion-finish",
  "remotionBin": "/absolute/path/video-editor/remotion-finish/node_modules/.bin/remotion",
  "musicLibraryIndex": "/absolute/path/video-editor/music-library/library-index.json",
  "ffmpeg": "/absolute/path/ffmpeg",
  "ffprobe": "/absolute/path/ffprobe"
}
```

## 9. Report

End with a PASS/FAIL table, one row per component above. Every FAIL row carries the exact next command that fixes it. State where the config was written and remind the user: rerunning this command is always safe; it never touches the music library and only replaces the runtime after a passing smoke test.
