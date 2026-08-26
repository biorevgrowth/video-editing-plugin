# Beat-locked recuts

Workflow for edits where cuts must land on a music track's beat — music
replacements, b-roll flashed "on the downbeat", montage cut to a beat. Distilled
from a client pods recut (2026-08, 11 versions to owner approval; patterns in
`video-production-patterns.md`).

## The three sync rules

1. **Anchor to loudness attacks, never to novelty.** Build the hit map with
   `scripts/boom_map.py` (1ms RMS envelope → boom peaks → per-hit attack start).
   Spectral-flux "onset strength" is novelty, not loudness — it will rank a quiet
   click above the stomp a viewer actually hears. A fitted BPM grid is also not
   sync: real tracks have pickup bars, stop-time gaps, and accents off the grid.

2. **Every visible cut lands 0–30ms BEFORE its attack, never after.** Snap the cut
   frame to the frame at or just before the attack. Video-leads-audio reads as
   tight; audio-leads-video reads as sloppy at even sub-frame error. "Visible cut"
   includes returns from inserts and any internal cut inside a b-roll clip — if a
   supplied clip has its own internal cut, slide the clip's in-point so that cut
   also rides a hit.

3. **Verify on the DELIVERED file** with `scripts/verify_beat_sync.py`
   (scene-detect → nearest-attack diff → assert [-33ms, +5ms] → assert stream
   start times are 0). Plan-side math cannot see pipeline defects. Re-verify after
   EVERY rebuild, not just the first.

## Known pipeline defects this catches

- **Renderer pts offset:** the staged concat renderer (`video_project.py render`)
  leaves video `start_time` at ~+0.021s while audio starts at 0. A `-c:v copy`
  finish ships that offset and every cut plays ~2/3 frame late. Fix: the finish or
  delivery encode runs the picture through `setpts=PTS-STARTPTS`.
- **Generation loss:** segment re-encode → concat → finish costs one generation per
  stage (a 7.2 Mbps master shipped at 4.4 Mbps). Iterate on the staged pipeline,
  but DELIVER with a single ffmpeg filter graph: frame-number trims straight from
  the masters (`trim=start_frame=N:end_frame=M`), per-branch overlays, one encode
  at crf 15 / preset slow. Re-run it after any EDL change.
- **AAC true-peak overshoot is bitrate-dependent:** on brickwalled masters,
  ffmpeg-native AAC overshot a −3 dBTP-limited PCM chain by +2.7 dB at 192k but
  only ~+0.5 at 320k. Working chain: measured gain → 4×-oversampled `alimiter`
  ceiling −2.5 to −3 dB → 320k AAC → measure the ENCODED file. Linear loudnorm
  cannot reach −14 LUFS against a −1.5 dBTP ceiling on hot masters.

## Claim/title interplay (ads with burned-in text)

- Audit every insert against the base's burned-in claim text timing (5fps frame
  strips) before placing it; each claim needs its read time or an equivalent burn.
- **A burned title must match the picture under it** (owner rule, enforced twice:
  "Keurig Compatible" over fog was rejected; over the brew shot approved).
- Burned titles without Remotion: pre-render transparent PNGs (PIL, Arial Bold
  white, triple-offset baked shadow, lower-center ~y=72%) and composite with
  `overlay` (+ `enable='between(t,a,b)'` for timed windows). This ffmpeg build has
  no `drawtext`. Client CDN graphics with white backgrounds get a rounded-card +
  drop-shadow treatment; a flat cutout loses annotation text on busy footage.

## Owner review loop

- Ask for b-roll in a **numbered folder in intended order**; scene-detect every
  supplied clip for internal cuts before slotting it.
- Owner redlines arrive as timestamp + instruction; each becomes one scoped
  rebuild. Render every version as a new numbered file in `renders/review/`.
- Owner-pasted stock links and CDN assets: download directly, record creator/URL/
  license/span in a provenance manifest (`graphics/assets/_stock-manifest.json`).
- Interpret ambiguous redlines toward the owner's established pattern, state the
  interpretation in the reply, and offer the alternative.
