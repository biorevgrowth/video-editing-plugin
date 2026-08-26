# Third-Party Notices

Provenance and license notices for material this plugin adapts, plus the one external component it deliberately does not bundle. Decisions recorded 2026-08-26.

## Remotion Agent Skills (NOT bundled; installed officially at setup)

- Upstream: https://github.com/remotion-dev/skills (standalone mirror, generated from `remotion-dev/remotion/packages/skills`)
- Revision reviewed: commit `7c5c10caa5294d01b168a08c9648b4deef717274` (2026-08-25)
- Decision: the standalone repository declares no license, and the source material lives inside the Remotion monorepo under the Remotion license, which forbids redistributing Remotion derivatives. This plugin therefore does NOT bundle the skill. `/video-editor:video-setup` installs it on each machine from the official source with the user's approval: `npx skills add remotion-dev/skills`.

## Remotion runtime license (each installing entity must confirm eligibility)

Remotion (the `remotion` and `@remotion/*` npm packages installed by setup) is free for individuals, non-profits, and for-profit organizations with up to 3 employees. Larger for-profit companies need a company license from https://remotion.pro. Each entity installing this plugin must confirm its own eligibility before rendering with Remotion. This file states the requirement only; it contains no client identity or eligibility evidence.

## samuelgursky/davinci-resolve-mcp (MIT)

- Upstream: https://github.com/samuelgursky/davinci-resolve-mcp
- What was adapted: the visual-analysis prompt and schema lineage (`DEFAULT_VISION_ANALYSIS_PROMPT`, media-analysis guide, sidecar four-layer split, frame selection reasons). Captured 2026-07-26 in `skills/video-editing/schemas/reference/upstream-davinci-resolve-mcp-visual-v2.md`; the adapted subset is `skills/video-editing/schemas/visual-analysis.v1.schema.json`.
- License: MIT. The upstream capture file and schema descriptions retain the attribution.

## HUANGCHIHHUNGLeo/claude-real-video (MIT)

- Upstream: https://github.com/HUANGCHIHHUNGLeo/claude-real-video
- What was adapted: the `frames.json` analysis-sidecar lineage cited in `skills/video-editing/schemas/video-analysis.v1.schema.json`.
- License: MIT. The schema description retains the attribution.

## known-speech.wav (locally generated fixture)

- File: `templates/fixtures/known-speech.wav`
- Provenance: generated with the macOS `say` text-to-speech command for this plugin; no third-party recording.
- Expected transcript (used by `/video-editor:video-setup` to verify local Whisper end to end): "The quick brown fox jumps over the lazy dog."
