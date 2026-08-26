# Analyzer calibration log

Boundary-detection discrepancies from live runs. Append a row for every false
positive or false negative. `scene_score` is the sidecar `shot_table`
boundary_score; `diff_value` is the signalstats channel value where available
(not currently exposed per-boundary in the sidecar; use `n/a` until the analyzer
records it).

| date | clip | t | scene_score | diff_value | verdict | note |
|---|---|---|---|---|---|---|
| 2026-07-26 | client source | 28.567 | — | tripped at 30 | FP | chroma channel tripped by handheld motion in dappled light at diff_threshold=30 (pre-existing row per test brief; not reproduced in this coffee-pods run) |
