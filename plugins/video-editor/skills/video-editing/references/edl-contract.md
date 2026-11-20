# EDL contract

`edit/final-edit.json` is the authoritative picture edit and graphics cue sheet. Scene and clip array order is timeline order.

The machine-readable shape is [final-edit.schema.json](final-edit.schema.json). The Python validator also enforces cross-field and filesystem rules that JSON Schema cannot express, including `end > start`, source-duration bounds, unique IDs, safe paths, and cue bounds.

```json
{
  "schemaVersion": "1.0",
  "project": {
    "id": "launch-video",
    "title": "Launch video",
    "client": "client-slug",
    "purpose": "organic"
  },
  "sourceRoot": "source",
  "output": {
    "width": 1920,
    "height": 1080,
    "fps": 24,
    "roughCut": "renders/rough/rough-cut.mp4",
    "fit": "contain",
    "background": "#000000",
    "videoCodec": "libx264",
    "audioCodec": "aac",
    "pixelFormat": "yuv420p",
    "sampleRate": 48000,
    "channels": 2,
    "crf": 18,
    "preset": "medium"
  },
  "scenes": [
    {
      "id": "intro",
      "title": "Intro",
      "candidateTakes": ["camera/A001C001.mp4", "camera/A001C003.mp4"],
      "selectionRationale": "C003 is the cleanest complete take and preserves the approved opening.",
      "clips": [
        {
          "source": "camera/A001C003.mp4",
          "start": 1.89,
          "end": 60.81,
          "reason": "Starts in room tone after the false start and ends after the completed sentence.",
          "firstWords": "Hey everyone ...",
          "audioGainDb": 0
        }
      ]
    }
  ],
  "graphics": {
    "timing": {
      "revealFrames": 13,
      "staggerFrames": 4,
      "overlayInFrames": 10,
      "overlayOutFrames": 8,
      "emphasisDelayFrames": 3
    },
    "cues": [
      {
        "id": "lower-third-1",
        "component": "LowerThird",
        "at": 1.2,
        "duration": 4.5,
        "transcriptAnchor": "it is Thariq from",
        "props": {
          "name": "Thariq",
          "role": "Claude Code"
        }
      }
    ]
  }
}
```

## Picture-edit rules

- `sourceRoot` and each clip `source` are relative project paths.
- Every scene has a unique lowercase ID, at least one candidate, a selection rationale, and at least one clip.
- Every clip has a source, `start`, `end`, and edit reason.
- `end` must be greater than `start` and cannot exceed the probed source duration.
- Use hard cuts in the FFmpeg rough cut. Add motivated transitions only after picture lock.
- The expected rough-cut duration is the sum of all clip durations.
- `audioGainDb` is optional and should make small per-clip corrections only. Perform final loudness work after assembly.

## Cutaways

Add an optional top-level `cutaways` array to the EDL after choosing cutaways in the storyboard. This example places a two-second cutaway at 3.5 seconds into the edit.

```json
{
  "cutaways": [
    {
      "source": "broll/product-detail.mp4",
      "at": 3.5,
      "duration": 2.0,
      "sourceStart": 1.0,
      "fit": "cover"
    }
  ]
}
```

Paths are relative to `sourceRoot`. `at` is measured in seconds on the assembled edit. `sourceStart` is measured on the cutaway clip and defaults to zero. `fit` defaults to `output.fit` and accepts the same values. Keep each window within the assembled edit and its source clip, with no overlaps. The rough cut retains the source programme audio and duration.

The renderer converts tagged BT.2020 HLG footage to Rec.709 for both the base picture and cutaways. Use the configured system FFmpeg build with `overlay` for cutaways and `lut3d` for HLG. Inspect the resulting color before applying a creative grade.

## Graphics rules

- `at` and `duration` are seconds on the assembled timeline.
- `transcriptAnchor` records the phrase used to derive the cue time.
- A cue must end within the picture duration.
- `component` identifies a registered Remotion component. It is not arbitrary executable code.
- `props` must pass the component's Zod schema.
- Shared timing values belong in `graphics.timing`; do not scatter magic frame counts through components.

## Output rules

- Width and height must be positive even integers.
- FPS must be positive.
- `fit` is `contain`, `cover`, or `stretch`.
- Platform dimensions are resolved before rendering and written into the EDL. Components consume them; they do not infer social-platform rules.
- The rough-cut renderer normalizes segments to these settings. Remotion may produce additional placement variants from the same locked edit.
- Remotion's bundled FFmpeg intentionally includes a reduced filter set. It can cut and normalize same-size footage, but a full FFmpeg build may be required for `contain` or `cover` resizing. Prefer keeping the rough cut at the camera-master geometry and producing placement crops in Remotion after picture lock.

## Known limits of the Remotion FFmpeg fallback

Measured against `@remotion/compositor-darwin-arm64` on 2026-07-24. Check your own build before
relying on any of this.

- **The binaries need `DYLD_LIBRARY_PATH` set to their own directory.** Without it they exit with
  `Library not loaded: libavdevice.dylib`. This is the first thing that fails when there is no
  system FFmpeg, and `--tool-root` does not set it for you.
- **The build ships 42 filters.** Present and sufficient for the core loop: `trim`, `atrim`,
  `concat`, `scale`, `crop`, `transpose`, `zscale`, `colorspace`, `tonemap`, `loudnorm`,
  `silencedetect`, `atempo`, `amix`, `volume`. Encoders are complete (`libx264`, `libx265`,
  `prores_ks`, videotoolbox variants, `aac`, `libmp3lame`, `pcm_*`, `png`, `mjpeg`).
- **Grading is not possible on this path.** `lut3d`, `eq`, `curves`, and `colorlevels` are all
  absent, so workflow step 7 cannot run here despite the tool-policy table naming FFmpeg as
  primary for grade application. Either install a full FFmpeg for the grade pass or apply colour
  in Remotion after picture lock.
- **No FFmpeg-native scene detection.** `select`, `scdet`, `showinfo`, and `metadata` are absent.
  Derive shot boundaries another way, and treat borderline detections as unconfirmed until you
  frame-check them.
- **No caption burn-in or overlays.** `drawtext`, `subtitles`, and `overlay` are absent, and
  `fade`/`xfade` are too. Captions, graphics, and transitions route through Remotion, which is
  what the tool policy already prescribes.
- **`-f null -` does not work.** The `wrapped_avframe` encoder is disabled, so analysis passes
  such as `silencedetect` and `loudnorm` must write to a real output file.

### Frame-rate verification

`verify` accepts the render when *either* `r_frame_rate` or `avg_frame_rate` matches the declared
fps. Both measures lie in ordinary conditions: concatenation pads the container tail by one audio
frame, dragging `avg_frame_rate` roughly 0.06 under nominal on short edits, while `r_frame_rate`
is a base tick rate that can come back as an integer multiple of the real rate. A divergent
`avg_frame_rate` warns rather than errors so genuine variable-frame-rate output still surfaces.
