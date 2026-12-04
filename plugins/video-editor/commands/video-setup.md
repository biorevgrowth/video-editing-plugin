---
description: "One-command environment setup and runtime sync for the video-editor plugin"
---

# /video-editor:video-setup

Idempotent environment setup. Run once after installing the plugin and again after every plugin update. Ask the user before every installation and every model download. Never claim PASS for a component without running its check in this session.

Supported hosts: macOS (Apple Silicon or Intel), and Windows 10/11 x64 run from Git Bash. Detect the platform FIRST. On any other platform, stop with an unsupported-host report; do not attempt Linux package commands.

Work through the components in order. Record every resolved value for the final config write.

## 0. Host gate (before anything else)

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/host-check.sh"   # prints macos | windows, or exits 2
```

Exit 2 is the stop: print its `unsupported: ...` line as the unsupported-host report and run no package commands at all. Linux and Windows on arm64 both stop here.

`macos` runs the macOS branch of each section below. `windows` runs the Windows branch, and every command in this file is run from **Git Bash** (the shell Claude Code uses on Windows), never `cmd.exe` or PowerShell. Capture the two canonical path roots once, up front, and use them for every argument handed to a native Windows `python.exe`, `node.exe` or `ffmpeg.exe`:

```bash
HOME_WIN=$(cygpath -am "$USERPROFILE")                       # C:/Users/Owner
PLUGIN_WIN=$(cygpath -am "${CLAUDE_PLUGIN_ROOT}")     # C:/Users/Owner/.claude/...
```

`cygpath -m` is the mixed form: a drive letter with forward slashes. Git Bash accepts it, and so do native Python and native Node, which is why it is also the only spelling this command writes into the config. Use `$HOME_WIN/video-editor` for the venv, runtime, and music library. Rebind the resolved paths in each shell call that needs them and quote each expansion. Store raw paths in the config.

### Windows packages: one prompt per install

Three packages may be installed on Windows, each with winget. Ask before each install, state what it is, and run them one at a time — never chain them. Decline is a FAIL row for that component, not an abort of setup.

| Component | winget id |
| --- | --- |
| FFmpeg + FFprobe | `Gyan.FFmpeg` |
| Python 3.13 | `Python.Python.3.13` |
| Node LTS | `OpenJS.NodeJS.LTS` |

winget does not update the PATH of a shell that is already open. After any install, resolve the new executable from its install location, or have the user open a fresh Git Bash and rerun this command. Check the resolved version before reporting PASS.

### Windows path resolution: `where.exe`, and never a Store stub

Resolve every Windows executable to a validated absolute path:

```bash
where.exe python.exe 2>/dev/null | tr -d '\r' | grep -iv '\\WindowsApps\\'
```

`where.exe` lists App Execution Aliases from `%LOCALAPPDATA%\Microsoft\WindowsApps\`. Those are zero-byte stubs that open the Microsoft Store instead of running the program, so they are skipped, never recorded. If every candidate is a stub, treat the tool as missing: install it with winget, or have the user turn its alias off under Settings → Apps → Advanced app settings → App execution aliases. `tr -d '\r'` drops the CRLF that `where.exe` emits. Check the candidates in order. Convert each with `cygpath -am`, verify its version and compatibility, then record the first usable absolute path. For Python, continue past any older or 32-bit installation.

## 1. ffmpeg and ffprobe

**macOS.** Run `ffmpeg -version` and `ffprobe -version`; resolve absolute paths with `command -v`. If missing: offer Homebrew (install Homebrew first if absent) and `brew install ffmpeg`

**Windows.** Resolve `ffmpeg` and `ffprobe` with `where.exe` as above and run `-version` on each. If missing, offer `winget install --id Gyan.FFmpeg --exact --source winget`. Gyan's build is the full one: it carries `lut3d`, which the HLG conversion route requires. Record both absolute paths.

## 2. Python environment (isolated, pinned)

**macOS.** Require Python 3.10 or newer. Two pin files exist, and `pin_set.py` names the one an interpreter takes: `requirements.txt` on Apple Silicon, `requirements-macos-intel.txt` for an x86_64 interpreter (an Intel Mac). The Intel file needs Python 3.10, 3.11 or 3.12, because its torch build has no wheel for any other version. Ask the host interpreter first, before the venv step:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/pin_set.py"   # prints the pin file, or exits 2 with the reason
```

Exit 2 means this is an x86_64 Python outside 3.10 to 3.12. If `python3.12` is already installed (`command -v python3.12`), use it in place of `python3` below; if not, offer `brew install python@3.12` first. Only after that exit 2, and only if `~/video-editor/venv` already exists, ask the user, then add `--clear` to the `venv` line: a venv keeps the Python that first built it, so building over it with another version changes nothing, and `--clear` empties it first. On every other run leave `--clear` off so a working venv is reused. Never edit a pin to fit the interpreter. Then create or reuse the virtual environment at `~/video-editor/venv`, and let the venv's own interpreter choose the file it installs:

```bash
python3 -m venv ~/video-editor/venv
REQ=$(~/video-editor/venv/bin/python "${CLAUDE_PLUGIN_ROOT}/skills/video-editing/scripts/pin_set.py") || exit 2
echo "pins: $REQ"
~/video-editor/venv/bin/python -m pip install -r "${CLAUDE_PLUGIN_ROOT}/$REQ"
```

If the second line exits 2, a reused venv was built by a Python the pins cannot take: ask the user, rebuild it with the interpreter named in the message (`python3.12 -m venv --clear ~/video-editor/venv`) and rerun the block. The `pins:` line names the file chosen; once pip has succeeded, record it for the report.

The venv's absolute python path becomes the config's `python` value. Check the caption PNG fallback dependency with `~/video-editor/venv/bin/python -c 'from PIL import Image, ImageDraw, ImageFont'`.

**Windows.** Require Python **3.11 or newer** (a fresh install uses 3.13) and a 64-bit interpreter. The floor is higher than macOS because the pinned `numpy==2.4.6` publishes no Windows wheel below 3.11; setup never downgrades a pin to fit an interpreter. Check both facts on the resolved interpreter before using it:

```bash
"$PY_HOST" -c 'import platform,struct; print(platform.python_version(), platform.machine(), struct.calcsize("P") * 8)'
# Require version 3.11 or newer, AMD64, and 64-bit pointers.
```

If it is missing, older than 3.11, or not `AMD64`, offer `winget install --id Python.Python.3.13 --exact --source winget`, then re-resolve. Then create the venv — on Windows the interpreter lives in `Scripts/`, not `bin/`:

```bash
"$PY_HOST" -m venv "$HOME_WIN/video-editor/venv"
PY="$HOME_WIN/video-editor/venv/Scripts/python.exe"
"$PY" -m pip install -r "$PLUGIN_WIN/requirements.txt"
"$PY" -c 'from PIL import Image, ImageDraw, ImageFont'
```

`$PY` (the `venv/Scripts/python.exe` path) becomes the config's `python` value. Torch and numba are large wheels; say so before the install starts.

Both hosts: never use `pip install --user` and never configure ambient Python for production commands.

## 3. Whisper model and known-speech verification

The pipeline uses the `medium` Whisper model by default (about 1.5 GB download, cached in `~/.cache/whisper/`, which on Windows is `$HOME_WIN/.cache/whisper/`). State the size, ask, then prefetch and verify end to end by transcribing the bundled fixture:

```bash
# macOS
~/video-editor/venv/bin/python -c "
import whisper
m = whisper.load_model('medium')
r = m.transcribe('${CLAUDE_PLUGIN_ROOT}/templates/fixtures/known-speech.wav')
print(r['text'].strip())"

# Windows
SMOKE=$(mktemp -d "$HOME_WIN/video-editor/.whisper-smoke.XXXXXXXX")
"$PY" "$PLUGIN_WIN/skills/video-editing/scripts/transcribe.py" \
  "$PLUGIN_WIN/templates/fixtures/known-speech.wav" "$SMOKE" --model medium --ffmpeg "$FFMPEG"
"$PY" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["text"])' \
  "$SMOKE/work/transcripts/normalized/known-speech.json"
```

On Windows remove the exact `$SMOKE` directory after checking the transcript. PASS only if the output matches the expected phrase in `THIRD_PARTY_NOTICES.md`: "The quick brown fox jumps over the lazy dog." (punctuation and case may vary; the words must match). An import-only check is not a PASS.

## 4. Node

Require Node 18 or newer; resolve its absolute path.

- **macOS**: if missing, offer `brew install node`.
- **Windows**: resolve with `where.exe node`, confirm with `"$NODE" --version`. If missing, offer `winget install --id OpenJS.NodeJS.LTS --exact --source winget`, then re-resolve. Record this absolute `node.exe` path as `NODE`: the config needs it (section 6), because on Windows Node is what launches Remotion.

## 5. Official Remotion best-practices skill

This plugin does not bundle the Remotion skill for license reasons. With the user's approval run the official installer:

```bash
npx skills add remotion-dev/skills
```

Choose the user-level / Claude Code target when the installer prompts. Afterward verify the `remotion-best-practices` skill is discoverable (list the install location) and record that path in the report. If the installer fails, mark this component FAIL with the manual fallback (run the same command later); do not block the rest of setup.

## 6. Versioned Remotion runtime (build beside, then cut over)

1. Read `version` from `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`; call it `pluginVersion`.
2. Create a fresh temporary build directory `~/video-editor/.runtime-build-{pluginVersion}/` (delete it first if it exists; it must start empty). Never copy into an existing directory.
3. Copy the contents of `${CLAUDE_PLUGIN_ROOT}/templates/remotion-finish/` into it and run `npm ci` there with npm from the resolved Node installation (the committed lockfile makes this reproducible; no implicit downloads beyond it). The same lockfile serves both hosts: the platform binaries are optionalDependencies, and npm installs the set that matches the host.
4. Windows dependency check — `npm ci` **skips** wrong-platform optional packages silently, so a missing native binary looks like a clean install and only fails later, at render time. On Windows, assert the host's binaries actually landed before the smoke test:

```bash
test -f node_modules/@remotion/compositor-win32-x64-msvc/package.json
test -f node_modules/@esbuild/win32-x64/package.json
test -f node_modules/@remotion/cli/remotion-cli.js
```

A missing file is a FAIL. Rerun `npm ci` in the build directory. For a compositor DLL load failure, offer the Microsoft Visual C++ 2015–2022 Redistributable (x64) before retrying.

5. Smoke test inside the build directory: stage color bars, render a still, inspect it, then clean the staged media. Remotion downloads Chrome Headless Shell into the runtime on its first render (a few hundred MB); on a fresh Windows machine, state that and ask before the first `still`.

```bash
mkdir -p public/jobs/setup-smoke
# Set SETUP_FFMPEG to ffmpeg on macOS or the resolved "$FFMPEG" on Windows.
"$SETUP_FFMPEG" -y -f lavfi -i "color=c=0x1a2633:s=576x1024:d=10:r=30" \
       -f lavfi -i "sine=frequency=220:duration=10" \
       -c:v libx264 -pix_fmt yuv420p -c:a aac public/jobs/setup-smoke/base.mp4

# macOS: the npm shim
node_modules/.bin/remotion still src/index.ts video-finish check.png --frame=45 \
  --props=fixtures/smoke-props.json

# Windows: node runs the CLI's JS entry (see the launcher note below)
REMOTION=("$NODE" "node_modules/@remotion/cli/remotion-cli.js")
"${REMOTION[@]}" still src/index.ts video-finish check.png --frame=45 \
  --props=fixtures/smoke-props.json
```

Inspect `check.png` for visible captions, then remove `check.png` and the exact `public/jobs/setup-smoke/` directory.

**Windows launcher.** `node_modules/.bin/remotion` is an `sh` shim: Git Bash can run it, but native Python and `cmd.exe` cannot, and the `remotion.cmd` sibling re-quotes its arguments on the way through `cmd.exe`. So Windows invokes `node` plus `node_modules/@remotion/cli/remotion-cli.js` through a Bash array, which passes paths with spaces exactly as given and depends on no PATH lookup. macOS keeps the shim it has always used.

6. Only after PASS: give the tested build its own permanent versioned home. **Never move, rename, or delete the runtime that is currently in use.**

```bash
STAMP=$(date +%Y%m%d-%H%M%S)
NEW=~/video-editor/runtime-{pluginVersion}-$STAMP
N=2; while [ -e "$NEW" ]; do NEW=~/video-editor/runtime-{pluginVersion}-$STAMP-$N; N=$((N+1)); done
mv ~/video-editor/.runtime-build-{pluginVersion} "$NEW"
```

The block above uses the macOS home. On Windows set the build and destination paths under `$HOME_WIN/video-editor` and record the absolute destination as `RUNTIME_WIN`.

The destination is always a fresh path, so this rename cannot clobber or nest into anything, and it does not touch the live runtime. Record `$NEW` as `remotionDir` for section 8 (on Windows record `$(cygpath -m "$NEW")`); the previous `remotionDir` from the existing config is the rollback target.

**The cutover is the atomic config write in section 8, not this move.** Until that config rename lands, the old runtime is still the live one and is completely untouched. If anything fails or is interrupted at any point before it, there is always exactly one working runtime and the config still points at it. Remove only the temporary build directory on failure.

Do not adopt the older pattern of moving the active runtime aside to a backup name and then moving the new build into the vacated path. Two directory renames cannot be atomic: an interruption between them leaves no runtime at all, and a same-day collision on the backup name makes `mv` nest the runtime *inside* the existing backup, so the next run fails with `Directory not empty`.

## 7. Persistent music library

Create `~/video-editor/music-library/` if absent. On Windows use `$HOME_WIN/video-editor/music-library` and record the selected absolute index path as `MUSIC_INDEX_WIN`. Copy `${CLAUDE_PLUGIN_ROOT}/templates/music-library/library-index.json` and its `README.md` there ONLY when `library-index.json` does not already exist. Never overwrite an existing index, tracks, or license files during setup or update.

If the user supplies an existing client library, use its absolute index path as `musicLibraryIndex`. Otherwise preserve the configured path on updates or use the default path on a fresh setup. If the selected index has no tracks, report that no music is available from it yet. Give the user its path and point to the [music library field guide](../templates/music-library/README.md) for registering licensed tracks. For a single project, the user can supply a different index to `video-produce`.

## 8. Atomic config write (this is the cutover)

Write the config to a temporary file, validate it as JSON, then rename it to `~/.video-editor.json`. All paths absolute; no `~` and no shell command strings. Assert that the launcher exists before writing: `remotionBin` executable on macOS, `node` and the `remotion-cli.js` file on Windows.

This single rename is what promotes the new runtime. Before it, the old runtime is live and untouched; after it, the new one is. There is no instant in between with no runtime, which is the guarantee the two-directory-rename pattern could not give. If the assertion fails, do not write: the old config keeps pointing at the old working runtime.

Keep the previous runtime directory on disk after a successful cutover so rollback is a config rewrite rather than a rebuild. Prune older runtimes only after the new config is live, and never prune the directory the current config points at. Installs created before versioned runtimes keep a legacy `~/video-editor/remotion-finish` directory; it stops being referenced once the new config is live and can be removed after the first successful render on the new runtime.

**macOS** — write this object:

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

**Windows** — the helper builds the same object with the Windows launcher and writes it atomically (temp file beside the target, re-read as JSON, then `os.replace`). It refuses any path that is not an absolute drive-letter path, and refuses to write if a recorded executable is missing:

```bash
"$PY" "$PLUGIN_WIN/skills/video-editing/scripts/setup_platform.py" \
  --plugin-version "{pluginVersion}" --home "$HOME_WIN" \
  --remotion-dir "$RUNTIME_WIN" --music-library-index "$MUSIC_INDEX_WIN" \
  --ffmpeg "$FFMPEG" --ffprobe "$FFPROBE" --node "$NODE" \
  --out "$HOME_WIN/.video-editor.json"
```

It prints the config path it wrote. Add `--print-only` to inspect the object without writing. The Windows object differs from the macOS one in exactly three places, and `video-produce` reads it the same way otherwise:

- `python` is `.../video-editor/venv/Scripts/python.exe`
- `remotionBin` is `{remotionDir}/node_modules/@remotion/cli/remotion-cli.js`
- a `node` key holds the absolute `node.exe`

**`node` is the launcher discriminator.** When the config has a `node` key, run Remotion as `("$node" "$remotionBin" ...)`; when it does not, the host is macOS and `remotionBin` is directly executable, as before. Every value is a raw path with no escaping, so quote it at the use site.

## 9. Report

End with a PASS/FAIL table, one row per component above, and name the host the gate returned and, on macOS, the pin file installed. Every FAIL row carries the exact next command that fixes it. State where the config was written and remind the user: rerunning this command is always safe; it never touches the music library and only replaces the runtime after a passing smoke test.
