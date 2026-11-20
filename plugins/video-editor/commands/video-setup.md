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

Never use `pip install --user` and never configure ambient Python for production commands. The venv's absolute python path becomes the config's `python` value. Check the caption PNG fallback dependency with `~/video-editor/venv/bin/python -c 'from PIL import Image, ImageDraw, ImageFont'`.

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

## 6. Versioned Remotion runtime (build beside, then cut over)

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

5. Only after PASS: give the tested build its own permanent versioned home. **Never move, rename, or delete the runtime that is currently in use.**

```bash
STAMP=$(date +%Y%m%d-%H%M%S)
NEW=~/video-editor/runtime-{pluginVersion}-$STAMP
N=2; while [ -e "$NEW" ]; do NEW=~/video-editor/runtime-{pluginVersion}-$STAMP-$N; N=$((N+1)); done
mv ~/video-editor/.runtime-build-{pluginVersion} "$NEW"
```

The destination is always a fresh path, so this rename cannot clobber or nest into anything, and it does not touch the live runtime. Record `$NEW` as `remotionDir` for section 8; the previous `remotionDir` from the existing config is the rollback target.

**The cutover is the atomic config write in section 8, not this move.** Until that config rename lands, the old runtime is still the live one and is completely untouched. If anything fails or is interrupted at any point before it, there is always exactly one working runtime and the config still points at it. Remove only the temporary build directory on failure.

Do not adopt the older pattern of moving the active runtime aside to a backup name and then moving the new build into the vacated path. Two directory renames cannot be atomic: an interruption between them leaves no runtime at all, and a same-day collision on the backup name makes `mv` nest the runtime *inside* the existing backup, so the next run fails with `Directory not empty`.

## 7. Persistent music library

Create `~/video-editor/music-library/` if absent. Copy `${CLAUDE_PLUGIN_ROOT}/templates/music-library/library-index.json` and its `README.md` there ONLY when `library-index.json` does not already exist. Never overwrite an existing index, tracks, or license files during setup or update.

If the user supplies an existing client library, use its absolute index path as `musicLibraryIndex`. Otherwise preserve the configured path on updates or use the default path on a fresh setup. If the selected index has no tracks, report that no music is available from it yet. Give the user its path and point to the [music library field guide](../templates/music-library/README.md) for registering licensed tracks. For a single project, the user can supply a different index to `video-produce`.

## 8. Atomic config write (this is the cutover)

Write the config to a temporary file, validate it as JSON, then rename it to `~/.video-editor.json`. All paths absolute; no `~` and no shell command strings. Assert that `remotionBin` exists and is executable before writing.

This single rename is what promotes the new runtime. Before it, the old runtime is live and untouched; after it, the new one is. There is no instant in between with no runtime, which is the guarantee the two-directory-rename pattern could not give. If the assertion fails, do not write: the old config keeps pointing at the old working runtime.

Keep the previous runtime directory on disk after a successful cutover so rollback is a config rewrite rather than a rebuild. Prune older runtimes only after the new config is live, and never prune the directory the current config points at. Installs created before versioned runtimes keep a legacy `~/video-editor/remotion-finish` directory; it stops being referenced once the new config is live and can be removed after the first successful render on the new runtime.

```json
{
  "configVersion": 1,
  "pluginVersion": "{pluginVersion}",
  "runtimeVersion": "{pluginVersion}",
  "python": "/absolute/path/video-editor/venv/bin/python",
  "remotionDir": "/absolute/path/video-editor/runtime-{pluginVersion}-{stamp}",
  "remotionBin": "/absolute/path/video-editor/runtime-{pluginVersion}-{stamp}/node_modules/.bin/remotion",
  "musicLibraryIndex": "{absolute path to the selected music-library index}",
  "ffmpeg": "/absolute/path/ffmpeg",
  "ffprobe": "/absolute/path/ffprobe"
}
```

## 9. Report

End with a PASS/FAIL table, one row per component above. Every FAIL row carries the exact next command that fixes it. State where the config was written and remind the user: rerunning this command is always safe; it never touches the music library and only replaces the runtime after a passing smoke test.
