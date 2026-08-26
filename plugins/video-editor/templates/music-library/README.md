# Music Library Index

`/video-editor:video-setup` copies `library-index.json` to `~/video-editor/music-library/library-index.json` the first time only. It is never overwritten by setup or updates. Register every music or SFX file you license there; `/video-editor:video-produce` reads it at the music review gate and will only suggest tracks whose license covers your project.

The plugin ships no music and no licenses. You license your own files and record the proof.

## Field guide

Top level:

- `source`: where the files were licensed (provider names).
- `scope`: the license holder. Who may use these files, and for which brand or entity. The produce command refuses any track whose scope does not cover the current project.
- `trackCount` / `totalMB`: keep current when you add files.
- `platform_limits`: provider download caps you must respect (`daily_download_cap`, `hit_on` date, free-text `note`).

Each entry in `tracks`:

```json
{
  "category": "uplift",
  "title": "Morning Run",
  "file": "tracks/uplift/morning-run.mp3",
  "durationSeconds": 128.0,
  "bpm": 120,
  "sizeMB": 4.2,
  "license_file": "licenses/morning-run-license.pdf",
  "licensed_to": "Your Company LLC"
}
```

The example above is a placeholder, not a real track. `file` and `license_file` are relative to the `music-library/` folder. Keep the license document next to the audio it covers.

Each entry in `sfx` follows the same idea with `format`, an optional `structure` note, and optional `trimmed` variants (`file` + `use`).

`pending` is a scratch list for files you plan to license (`slug`, `dl` link, `cert` confidence 1-5, `category`).

Download etiquette: when pulling from a third-party account, fetch 2 or 3 files per burst, never bulk.
