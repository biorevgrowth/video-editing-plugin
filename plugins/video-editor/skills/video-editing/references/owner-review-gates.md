# Owner Review Gates

What the owner checks at each gate artifact. Complements review-checklist.md (technical QA); this file is the taste layer. Claude presents each artifact and waits; the owner reviews with these questions.

## Gate 1: Beat map (multi-source jobs only)
A beat map is a table of beats (distinct things the speaker says) against source clips: which clips cover each beat, the winning take, and the rationale. Produce it before the storyboard when takes from multiple sources compete. Single-source jobs start at Gate 2.
- Any beat missing that the client cares about?
- For each contested beat, does the winner's rationale match the brief's priority order, or did delivery quietly beat accuracy?
- Anything marked "no usable take": decide now to cut the beat or request a reshoot.

## Gate 2: Storyboard
- Read the intent column alone, top to bottom. Is that the argument to make to a customer? A wrong spine cannot be fixed downstream.
- Does the one thing land early enough for the platform's drop-off?
- Scan rejected takes for anything worth keeping (credibility beats often hide here).

## Gate 3: Cutaway plan + boundary strips
Boundary strips are frames extracted at roughly +/-0.5s around each proposed cutaway in and out point (ad-hoc ffmpeg extraction is fine; no dedicated script exists).
- For each cutaway read the three columns together: word spoken / what the frame literally shows / why. Any mismatch is a claim error.
- Protected-frames list: is the speaker's best moment on it?
- Return frames: gesture or expression peak, never a blink or mid-word mouth shape. Judged as stills, a wrong one costs a one-line EDL edit here versus a re-render later.
- Source tiers: anything fetched fresh that the licensed library already had?

## Gate 4: Rough-cut proxy
- Watch once without stopping. Mark timestamps where attention dips or a cut clunks; do not diagnose on the first pass.
- Second pass on the marks only. Deliver redlines as "at 0:42, X"; timestamped notes convert directly to EDL edits.
- Anything caught here that a gate should have caught becomes a /directive.
