# Storyboard contract

The storyboard is the plan-stage owner gate for any edit built from reviewed
footage — especially multi-source jobs (review N videos, pull the best parts,
cut one final). It is authored AFTER transcription and shot mapping and BEFORE
the EDL. The approved storyboard is the spec; `edit/final-edit.json` implements
it. If a cut in the EDL has no beat in the approved storyboard, that is scope
drift, not editing.

`work/storyboard/storyboard.json` is the machine artifact;
`scripts/storyboard.py` renders it to `work/storyboard/storyboard.md` with one
extracted frame per beat for human review.

```json
{
  "schemaVersion": "1.0",
  "project": "founder-jungle-cut",
  "direction": "problem -> why Brazil -> what makes our beans different -> CTA, 60-90s vertical, confident and warm",
  "beats": [
    {
      "id": "hook-boring-alone",
      "intent": "Open on tension: our own bean is boring alone",
      "voText": "if I'm only roasting a Brazil by itself, it's a totally boring coffee",
      "anchor": {
        "source": "take2.mp4",
        "start": 10.54,
        "end": 14.3
      },
      "pictureSource": "take2.mp4",
      "pictureAt": 12.0,
      "overlay": "none",
      "candidates": [
        {
          "source": "take1.mp4",
          "why_rejected": "same line delivered flat, false start on 'roasting'"
        },
        {
          "source": "take3.mp4",
          "why_rejected": "stronger energy but clips the final consonant"
        }
      ],
      "notes": "cut on word onset 'if', not the discourse 'And'"
    }
  ]
}
```

## Field rules

- `id`: unique, lowercase-kebab. Becomes the EDL scene id on implementation.
- `intent`: one line, what this beat does for the argument — not a description
  of the footage.
- `voText`: the words the viewer hears, quoted from the transcript (post
  corrections). Empty string for picture-only beats.
- `anchor`: the transcript span backing `voText` — source-relative path, start
  and end seconds in that source. Times must lie within the probed source
  duration.
- `pictureSource` / `pictureAt`: what is on screen and the representative
  timestamp the storyboard frame is pulled from. May differ from the anchor
  source (cutaway over VO).
- `candidates`: every take considered for this beat, with a written
  `why_rejected` per loser. Skill rule 3 (never choose takes from filenames or
  order) is enforced HERE, at plan time.
- `overlay`: the finishing plan for the beat — "none", caption text behavior,
  emphasis headline ("chip: HARMONIZER"), lower-third, end card.
- `notes`: edit mechanics worth carrying into the EDL (cut points, breaths,
  known defects to avoid).

## Review protocol

1. Render `storyboard.md`, show the owner. Each beat = frame + intent + VO +
   overlay + rejected-take rationale.
2. Owner redlines beats (reorder, swap take, cut beat, change overlay) on the
   storyboard — never on a render.
3. Author the EDL only from the approved storyboard; scene ids trace 1:1.
4. Changed plan mid-edit? Change the storyboard first, then the EDL.

`--from-edl` exists to retrofit a storyboard from an existing
`final-edit.json` (id, firstWords as voText, clip midpoint as pictureAt) —
useful for reviewing legacy cuts, not a substitute for plan-stage authoring.
