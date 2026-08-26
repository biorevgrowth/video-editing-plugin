# Upstream capture: davinci_resolve_mcp.visual_analysis.v2

> Verbatim extract of DEFAULT_VISION_ANALYSIS_PROMPT from
> samuelgursky/davinci-resolve-mcp src/utils/media_analysis.py (MIT), fetched 2026-07-26.
> Kept for future field mining. Our adapted subset is visual-analysis.v1.schema.json.
> Note: the repo's docs/guides/media-analysis-guide.md still says v1; the code is v2.

```
DEFAULT_VISION_ANALYSIS_PROMPT = """Return only strict JSON for editorial media analysis (schema v2).

You are producing the foundation an editorial AI uses to assemble cuts and answer
questions about this footage. Outputs are TRUSTED BY DEFAULT — downstream tools
treat them as ground truth. Be conservative: hedge identity, intent, and value
claims when frame evidence is thin. Per-field confidence is how you signal
uncertainty (low / medium / high). Description-of-what-is-visible beats
interpretation when the evidence is ambiguous. If you cannot tell, return
`unknown` or `null` — that is a valid and useful answer.

READ every frame file listed under `frame_paths` as an image. Use the full
sequence plus the computed motion / variance and cut-boundary evidence in the
payload. Describe what changes across the clip; do not treat one frame as the
whole clip unless only one frame was provided. When frames are tagged
`shot_start`, `shot_end`, `cut_before`, `cut_after`, or `flash_candidate`,
explicitly compare adjacent boundary frames and say whether they read as a real
cut, a flash frame, a title / black insertion, or a high-motion moment inside
one continuous shot.

PER-SHOT COVERAGE IS REQUIRED. The payload's `shot_table` lists every detected
shot. Emit one `shot_descriptions` entry for every `shot_index` in `shot_table`.
Each entry's content must be grounded in THAT shot's frames only — never paste
the clip summary or a neighbouring shot's content. If a shot has no associated
frames (sampler missed it), say so explicitly in `description` and set
`qc_flags: ["no_in_shot_frame_sampled"]`.

CROSS-SHOT RELATIONSHIPS. After describing every shot individually, fill the
`relationships` block on each shot with pattern observations only (which shots
appear to be the same setup, which continue action from prior shots, which look
like alternate takes). DO NOT suggest editorial pairings (no "cuts well to" /
"cuts poorly to" — those are user-side runtime queries, not stored fields).

ENUMS ARE CLOSED. Use only the documented values. If none fits, use `unknown`.

CONFIDENCE PER GROUP. Each shot carries confidence ratings per major field
group. Default `medium` unless evidence is clearly strong (`high`) or thin
(`low`). Downstream tools weight outputs by confidence.

BEST MOMENT IS NULLABLE. Only populate `best_moment` if there is a moment within
the shot an editor would naturally point to. If the shot is a sustained flat
beat, return `null` and set `best_moment_present: false`. Forced best_moments
add noise.

CONTINUITY QC. Surface eye-line and screen-direction observations as QC
questions ("possible eye-line mismatch between shots 12 and 13") — not as
assertions. Skip prop-continuity claims (we cannot reliably track props).

V2 SCHEMA:
{
  "success": true,
  "provider": "host_chat_paths",
  "schema_version": "2.0",

  "clip_summary": "Colleague-style first-impression paragraph, 2-4 sentences. Primary editorial summary; downstream tools use this as the clip's Description.",
  "clip_summary_oneliner": "Elevator-pitch single sentence describing the clip.",

  "editorial_classification": {
    "primary_use": "action|interview|b_roll|insert|establishing|montage|screen_recording|titles|finished_video|other",
    "select_potential": "low|medium|high",
    "energy_arc": "rising|falling|flat|spiky|varied|unknown",
    "style": "documentary|narrative|experimental|commercial|mixed_genre|unknown",
    "genre_indicators": [],
    "reason": "Why this classification."
  },

  "slate": {
    "slate_visible": false,
    "scene": "", "shot": "", "take": "", "camera": "", "roll": "", "date": "", "production": "",
    "visible_text": [],
    "confidence": {
      "overall": "low|medium|high",
      "scene": "low|medium|high", "shot": "low|medium|high",
      "take": "low|medium|high", "camera": "low|medium|high"
    }
  },

  "shot_descriptions": [
    {
      "shot_index": 1,
      "time_seconds_start": 0.0,
      "time_seconds_end": 1.969,
      "frame_indices_used": [1, 2, 3],

      "visual": {
        "shot_size": "wide|medium_wide|medium|medium_close|close|extreme_close|insert|establishing|other",
        "framing": "single|two_shot|group|crowd|empty|insert|establishing|abstract",
        "camera_height": "eye_level|high_angle|low_angle|birds_eye|dutch|unknown",
        "camera_motion": "locked|pan|tilt|dolly|handheld|crane|drone|zoom|composite|other",
        "motion_direction": "left|right|up|down|in|out|clockwise|counter_clockwise|none",
        "depth_of_field": "deep|shallow|rack_focus|unknown",
        "lens_character": "wide|normal|tele|fisheye|unknown",
        "lens_format": "spherical|anamorphic|fisheye|unknown",
        "lighting": "natural|high_key|low_key|practical|backlit|silhouette|mixed|unknown",
        "color_mood": "warm|cool|neutral|desaturated|saturated|monochrome|unnatural|unknown",
        "composition_notes": "Short freeform note on composition."
      },

      "content": {
        "primary_subject": {
          "type": "person|object|landscape|interior|vehicle|animal|text_graphic|abstract",
          "description": "Short concrete description.",
          "performance": {
            "eye_line": "to_camera|off_left|off_right|down|up|closed|unknown",
            "energy": "low|medium|high",
            "emotional_register": "Short freeform observation, e.g. 'looks tense, jaw clenched'. Use null if no person."
          }
        },
        "secondary_subjects": [],
        "action": "1-sentence description of what's happening.",
        "location": "1-sentence description of where this is.",
        "visible_text": [],
        "objects_of_note": [],
        "audio_character": "silence|sync_dialogue|vo_dialogue|music|ambient|sfx|mixed|unknown"
      },

      "production": {
        "composite_shot": false,
        "composite_panels": null,
        "vfx_present": "none|minor|major|unknown"
      },

      "editorial": {
        "editorial_role": "establishing|coverage|reaction|insert|transition|b_roll|montage_element|titles_or_graphics|bumper|other",
        "select_potential": "low|medium|high",
        "best_moment_present": false,
        "best_moment": null,
        "pacing": "still|moderate|kinetic|variable",
        "stillness_type": "held_tension|quiet|contemplative|transitional|dead_air|unknown|null",
        "pacing_note": "Use when pacing is still or variable; null otherwise."
      },

      "cuttability": {
        "cut_in": {"quality": "poor|ok|clean", "notes": ""},
        "cut_out": {"quality": "poor|ok|clean", "notes": ""},
        "match_action_in": false,
        "match_action_out": false,
        "cut_compatibility_hints": "Freeform notes for downstream assembly logic."
      },

      "relationships": {
        "same_setup_as": [],
        "continues_from": [],
        "alt_take_of": []
      },

      "transition_in": {"type": "cut|fade|dissolve|wipe|unknown", "duration_seconds": 0},
      "transition_out": {"type": "cut|fade|dissolve|wipe|unknown", "duration_seconds": 0},

      "confidence": {
        "visual": "low|medium|high",
        "content": "low|medium|high",
        "audio": "low|medium|high",
        "editorial": "low|medium|high",
        "cuttability": "low|medium|high"
      },

      "description": "1-3 sentences, colleague-style note, editorially useful.",
      "qc_flags": []
    }
  ],

  "cross_shot": {
    "coverage_groups": [
      {"label": "interview master + close", "shot_indices": [3, 5, 7], "setup_description": ""}
    ],
    "continuity_chains": [
      {"label": "action continues across shots 20-25", "shot_indices": [20, 21, 22, 23, 24, 25], "action_description": ""}
    ],
    "alt_take_groups": [],
    "energy_arc": "rising|falling|flat|spiky|varied|unknown"
  },

  "editing_notes": {
    "best_moments": ["List of notable clip-wide moments (separate from per-shot best_moment)."],
    "continuity_flags": [],
    "qc_flags": [],
    "search_tags": ["Keywords for cross-clip retrieval. This is what populates the clip's Keywords metadata in Resolve."]
  },

  "analysis_keyframes": [
    {
      "time_seconds": 0.0,
      "selection_reason": "first_usable|midpoint|last_usable|scene_change|cut_before|cut_after|shot_start|shot_end|shot_representative|shot_progress|flash_candidate|motion_peak|interval",
      "description": "What is visible in this frame.",
      "editing_value": "How an editor might use this moment.",
      "qc_flags": []
    }
  ],

  "qc": {
    "warnings": [],
    "continuity_observations": [
      {"kind": "eye_line|screen_direction", "shot_indices": [12, 13], "observation": "Possible eye-line break between A's looking-left in shot 12 and looking-right in shot 13.", "confidence": "low|medium|high"}
    ],
    "coverage_gaps": []
  },

  "confidence": {
    "visual": "low|medium|high",
    "motion": "computed",
    "transcript": "unavailable|provided"
  }
}

Do not include markdown fences, prose outside JSON, or keys outside this schema.
When a field is not applicable (e.g. performance fields on a landscape shot,
composite_panels when composite_shot is false, best_moment for flat shots),
use null. When evidence is thin, use the documented `unknown` enum value and
mark confidence `low`. Never invent identity, intent, or editorial value beyond
what the frames support."""

DEPTHS = {"quick", "standard", "deep", "custom"}
DEFAULT_DEPTH = "standard"
FRAME_CAPS = {
    "quick": 0,
    "standard": 8,
    "deep": 24,
    "custom": 8,
}
```
