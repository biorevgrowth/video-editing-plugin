# Video Production Patterns

> Music-driven editing, delivery encoding, and the owner review loop. Born from a
> client pods recut (2026-08, 11 versions to approval). Tooling promoted to
> this skill's scripts — these patterns are the WHY behind those scripts.

---

### Beat-Locked Cuts: Loudness Attacks, Never Late

**Confidence**: LOW (1 example)
**Date**: 2026-08-12
**Source**: client pods recut, 2026-08 (internal delivery)
**Tags**: [beat-sync, music, editing]

**Context**: Any edit where cuts must land "on the beat" of a music track.

**Pattern**: Three rules, each independently load-bearing:
1. Sync to a **loudness map** (1ms RMS envelope → boom peaks → per-hit ATTACK start), never to spectral-flux "strength" — flux novelty ranks quiet clicks above the stomps a viewer actually hears.
2. Every visible cut lands **0–30ms BEFORE the attack, never after** — video-leads-audio reads as tight; audio-leads-video reads as sloppy, even at sub-frame error.
3. A fitted BPM grid is not sync. Real tracks have pickup bars, stop-time gaps, and accent patterns off the bar grid; anchor to measured hits.

**Evidence**:
- v1 (fitted 95.8 BPM grid, ±20ms) and v2 (flux onsets) both owner-rejected as "not timed"; the flux detector had scored a quiet click "1.00" while 0.7–0.8-envelope stomps went unmarked.
- v3 (boom attacks, all cuts ≤30ms early) through v11 held owner approval across 9 content rebuilds without a single further timing note.

**Example**: `boom_map.py` in the video-editing skill; per-cut ledger in the project's assemble_final.sh header.

**Notes**: Untested on legato/ambient tracks with soft onsets (attack estimation may need a different threshold). Promote after a second music-locked edit passes owner review on the first timing pass.

---

### Verify Timing on the Delivered File, Not the Plan

**Confidence**: LOW (1 example)
**Date**: 2026-08-12
**Source**: client pods recut, 2026-08 (internal delivery)
**Tags**: [verification, ffmpeg, debugging]

**Context**: Any claim that "cuts are on the beat" or timing-critical AV work.

**Pattern**: Scene-detect the rendered deliverable and diff detected cut times against measured attack times. Plan-side math cannot see pipeline defects. Two found this way: the skill's concat renderer leaves video start_time at +0.021s while audio starts at 0 (every cut plays ~2/3 frame late through `-c:v copy` finishing — fix: reset video pts in the finish encode), and mixed early/late anchor placement that averaged to "correct" but felt loose.

**Evidence**: v2 measured a uniform +20.7ms picture delay invisible in the EDL; the owner heard it before the measurement found it.

**Example**: `ffmpeg -vf "select='gt(scene,0.1)',showinfo"` on the deliverable → nearest-attack diff table; assert all in [-33ms, +5ms].

---

### Iterate Staged, Deliver Single-Pass

**Confidence**: LOW (1 example)
**Date**: 2026-08-12
**Source**: client pods recut, 2026-08 (internal delivery)
**Tags**: [encoding, ffmpeg, quality]

**Context**: Multi-segment picture edits assembled with ffmpeg.

**Pattern**: The staged pipeline (segment re-encode → concat → finish) is right for iteration but costs a generation per stage — the base master dropped 7.2→4.4 Mbps over three crf18 generations and the owner saw it. Delivery = ONE ffmpeg filter graph: frame-number trims straight from the camera/editor master, per-branch overlays, crf 15 preset slow. Keep both paths; re-run the single-pass after any EDL change.

**Evidence**: v4's single-pass encode restored visible sharpness (6.9 Mbps, side-by-side confirmed) with identical timeline; owner approved quality only after this change.

---

### Burned Titles: PIL PNGs, and the Title Must Match the Picture

**Confidence**: LOW (1 example)
**Date**: 2026-08-12
**Source**: client pods recut, 2026-08 (internal delivery)
**Tags**: [titles, graphics, brand]

**Context**: Claim text burned over footage when Remotion is overkill or drawtext is unavailable.

**Pattern**: Pre-render each title as a transparent PNG (PIL, Arial Bold, white, triple-offset baked shadow, lower-center ~y72%) and composite with ffmpeg `overlay` (+`enable=` for timed windows). Owner rule enforced twice: **a burned claim must match what's on screen** ("Keurig Compatible" over fog = rejected; over the brew shot = approved). Client CDN graphics with white backgrounds get the rounded-card + drop-shadow treatment — a flat cutout loses annotation text on busy footage.

**Evidence**: 5 titles shipped this way in the approved v11; the fog-title mismatch and the flat-cutout card were both owner-visible defects before the fix.

---

### AAC True-Peak Overshoot Is Bitrate-Dependent

**Confidence**: LOW (1 example)
**Date**: 2026-08-12
**Source**: client pods recut, 2026-08 (internal delivery)
**Tags**: [audio, loudness, encoding]

**Context**: Hitting -14 LUFS / -1.5 dBTP on brickwalled music masters through ffmpeg's native AAC.

**Pattern**: Measure true peak AFTER encode: on a clipped master, native AAC at 192k overshot +2.7 dBTP over the limited PCM; 320k overshot ~+0.5. Working chain: measured gain → 4×-oversampled alimiter at a -2.5 to -3 dB ceiling → 320k AAC → verify the encoded file. Linear loudnorm cannot hit target against the TP ceiling on hot masters (known); dynamic two-pass pumps.

**Evidence**: Sweep table in the project's finish_audio.sh comments; final -14.39 LUFS / -1.53 dBTP held byte-identical across 8 rebuilds.

---

### Owner Redline Loop for Video

**Confidence**: LOW (1 example)
**Date**: 2026-08-12
**Source**: client pods recut, 2026-08 (internal delivery)
**Tags**: [review-loop, client-workflow]

**Context**: Iterating a cut with a non-editor owner reviewing renders.

**Pattern**: What made 11 versions fast instead of painful:
- Owner supplies b-roll in a **numbered folder in intended order** — zero selection ambiguity.
- Redlines as **timestamp + instruction** ("0:05 cut b-roll with title X"); each becomes a scoped rebuild.
- Every version is a new numbered file in renders/review/ (owner compares; nothing overwritten).
- Owner-pasted stock links and CDN assets are pulled directly and logged in a provenance manifest.
- Interpret ambiguous redlines toward the owner's established pattern (here: every claim gets b-roll + matching burned title), state the interpretation in the reply, and offer the alternative.

**Evidence**: v5→v11 averaged one rebuild per redline message with no timing/quality regressions (boundaries re-verified every build).
