# biorevgrowth-tools

Private Claude Code plugin marketplace distributing the `video-editor` plugin to consulting clients.

## What ships here

One plugin: `plugins/video-editor`. It packages a transcript-first video editing workflow for Claude Code: local Whisper transcription, storyboard and review gates, EDL picture cuts via FFmpeg, Remotion captions and finishing, and measured delivery QA. Client-facing documentation lives in `plugins/video-editor/README.md`.

## Sync model

The internal source repository is the source of truth. This repo is the sanitized distribution copy. To ship an update:

1. Re-apply the decoupling and redaction steps from the internal plan for any changed file.
2. Run `plugins/video-editor/scripts/verify-sanitization.sh --self-test` and require a clean pass.
3. Bump `version` in `plugins/video-editor/.claude-plugin/plugin.json` (the single version source; the marketplace entry deliberately omits `version`).
4. Commit and push. Clients update manually: `/plugin marketplace update biorevgrowth-tools`, `/plugin update video-editor@biorevgrowth-tools`, restart Claude Code, then `/video-editor:video-setup`.

## Handoff checklist (per client)

- [ ] Licensing gate complete: `plugins/video-editor/THIRD_PARTY_NOTICES.md` current; the client's Remotion runtime eligibility confirmed and recorded internally (never in this repo)
- [ ] Client GitHub account added as read collaborator on this repo
- [ ] Client verified `gh auth status` works on their machine
- [ ] Client README install block sent
- [ ] Optional walkthrough call scheduled
