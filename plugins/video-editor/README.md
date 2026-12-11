# video-editor

Transcript-first video editing driven by Claude Code. Claude transcribes your footage locally, proposes a storyboard you approve before anything is cut, then executes the edit: FFmpeg picture cuts, a graded look you pick, kinetic captions and finishing graphics rendered with Remotion, and measured delivery QA. Everything renders on your machine; your footage never leaves it by default.

## New in 1.6.0

- Remotion 4.0.549 (was 4.0.438) in the render runtime. Finished renders are unchanged: the same job rendered on both versions gives identical frames. Run `/video-editor:video-setup` after updating so the runtime moves to the new version.

## New in 1.5.0

- Intel Macs: setup installs a separate set of pinned Python packages on an Intel Mac (torch 2.2.2, numba 0.62.1, numpy 1.26.4), because the newer builds are published for Apple Silicon only. An Intel Mac needs Python 3.10, 3.11 or 3.12; setup offers 3.12 when it is missing.

## New in 1.4.0

- Windows 10 (version 1809 or later) and Windows 11 support on x64 PCs, with the same storyboard, grade, music, and delivery checks as on macOS.

## New in 1.3.0

- Audio continuity QA (`av_qa.py`) on every delivered file and every cut clip: audio and video stream lengths, a full silence map where every silence must match a planned window such as the end card, and, for each cut clip, a check that its transcript still carries every sentence of its source span. It catches a cut that lost audio while the picture looked right.

## New in 1.1.0

- Add storyboard-led b-roll cutaways and convert HLG footage to Rec.709.
- Size finishing graphics to the output, keep captions visible during emphasis, and add an optional logo intro over the opening picture.
- Support FFmpeg 9 filter listings and a custom FFmpeg command in verification.
- Configure an existing licensed music library, trim leading silence from the music bed, and use the same client word list for final speech QA.
- Include Pillow in setup for the caption PNG fallback.

## GitHub access

None needed. The plugin repository is public, so `/plugin marketplace add` reads it without a GitHub account and without anyone granting you access. Installing does need `git` on the machine: macOS provides it with the Xcode command line tools, and on Windows it comes with Git for Windows.

## Install

Inside Claude Code, run these three commands in order:

```
/plugin marketplace add biorevgrowth/video-editing-plugin
/plugin install video-editor@biorevgrowth-tools
/video-editor:video-setup
```

Commands from installed plugins are namespaced: type `/video-editor:` and both commands autocomplete. Setup asks before it installs anything and finishes with a PASS/FAIL report.

Zip fallback (only if GitHub is not reachable from the machine): unzip the delivered archive, then `/plugin marketplace add /path/to/video-editing-plugin`. This is a one-time channel; every update needs a replacement zip.

## Install on Windows

1. Confirm you have Windows 10 (version 1809 or later) or Windows 11 on an x64 PC and about 8 GB free. Check that `winget --version` works in PowerShell. If WinGet is missing, install or update [Microsoft App Installer](https://learn.microsoft.com/en-us/windows/package-manager/winget/#install-winget).
2. Install [Git for Windows](https://git-scm.com/install/windows) and [native Claude Code](https://code.claude.com/docs/en/setup#install-on-native-windows). Launch Claude Code from Git Bash so it can use its Bash tool.
3. Run the three plugin commands in [Install](#install). Approve the FFmpeg, Python, and Node LTS installs when prompted. If an installer changes PATH and setup cannot find the tool, reopen Git Bash and Claude Code, then rerun `/video-editor:video-setup`.
4. When setup reports PASS, make your first edit. A footage path with spaces needs quotes, for example `/video-editor:video-produce your-brand "C:/Users/Jamie/Videos/First edit"`.

## Requirements

- macOS on Apple Silicon or Intel, or Windows 10/11 on x64 (see Windows version and shell requirements above)
- On an Intel Mac, Python 3.10, 3.11 or 3.12 (setup offers to install 3.12)
- About 8 GB free disk: the Whisper `medium` transcription model (about 1.5 GB), the Remotion runtime, and working render space
- `git` on the machine (macOS: the Xcode command line tools; Windows: Git for Windows). No GitHub account or permission
- Setup installs the remaining approved dependencies (ffmpeg, an isolated Python environment, Node, the official Remotion best-practices skill)

## Your first edit

1. Put your footage files in one folder. Use the original camera or phone exports, not WhatsApp or Messenger transfers.
2. Run `/video-editor:video-produce your-brand /path/to/that/folder`.
3. Approve or redline the storyboard. Nothing is cut before you approve it.
4. Pick the grade from three labeled previews, then pick the music from your library.
5. Receive the finished video and its QA report in the project's `renders/` folder.

## What is not included

Music files and music licenses. You license your own tracks and register them in the library index that setup creates (path shown in the setup report; see its README for the format). The produce command only suggests tracks whose license covers your project.

## Privacy

Transcription runs locally through Whisper by default. No footage or audio is uploaded anywhere without your explicit authorization. Temporary Remotion staging media is cleaned up after each verified delivery.

## Remotion license

The finishing renderer uses Remotion. Remotion is free for individuals, non-profits, and for-profit organizations with up to 3 employees; larger for-profit companies need a company license from remotion.pro. The current terms are at https://github.com/remotion-dev/remotion/blob/main/LICENSE.md. Confirm your own eligibility before production use. This note states the requirement and is not legal advice.

## Updates and support

Updates are manual. Run, in order:

```
/plugin marketplace update biorevgrowth-tools
/plugin update video-editor@biorevgrowth-tools
```

Then run `/reload-plugins` (or restart Claude Code if that command is unavailable in your version; either activates the new plugin version) and run `/video-editor:video-setup` again. Setup synchronizes the render runtime to the new version and never touches your music library. If you skip setup after an update, `/video-editor:video-produce` stops and tells you to run it.

Support: contact Shaun.
