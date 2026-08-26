# Workspace contract

Use one isolated directory per edit. The directory is portable and contains every decision needed to reproduce the finished video.

```text
video-project/
├── project.json                 # Brief, privacy, placements, owners
├── source/                      # Read-only camera masters and supplied audio
├── script/                      # Approved script, outline, pronunciations
├── work/
│   ├── inventory.json           # ffprobe inventory
│   ├── transcripts/
│   │   ├── raw/                 # Unmodified provider responses
│   │   └── normalized/          # Stable transcript contract
│   ├── cuts/                    # Re-encoded EDL segments
│   ├── grade-previews/          # Labeled grade choices
│   └── analysis/                # Silence, loudness, comparison reports
├── edit/
│   └── final-edit.json          # Picture EDL and graphics cue sheet
├── grade/
│   ├── luts/                    # Approved LUT files
│   └── grade.json               # Input profile and chosen transform
├── graphics/
│   ├── brand/                   # Client logo, fonts, design tokens
│   ├── assets/                  # Supplied graphic sources
│   └── remotion/                # Programmed graphics project
└── renders/
    ├── rough/                   # Picture-only review cut
    ├── review/                  # Frames and motion proxies
    ├── final/                   # Approved masters and platform variants
    └── reports/                 # Verification and asset manifests
```

## Path rules

- Resolve `sourceRoot`, output, and asset paths from the project root.
- Store only relative paths in project artifacts so the project can move.
- Reject source paths that escape `sourceRoot`.
- Never write generated files into `source/`.
- Do not commit large client media unless the repository explicitly tracks it.

## Ownership

| Artifact | Owns |
|---|---|
| `project.json` | Intent, privacy, output placements, approvals |
| `inventory.json` | Observed source metadata |
| normalized transcripts | Searchable spoken content and word timing |
| `final-edit.json` | Take selection, cut points, narrative order, cue timing |
| `grade.json` | Camera input profile and selected grade |
| Remotion source | Reusable programmed visual treatment |
| verification report | Measured properties of a specific render |
| asset manifest | Delivery identity and provenance |

Do not duplicate an edit decision across artifacts. If a cut time changes, change the EDL and regenerate downstream outputs.
