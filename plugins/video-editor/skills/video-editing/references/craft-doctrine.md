# Video Editing Craft Doctrine

Run these checks before presenting an artifact at an owner gate. This doctrine is Claude's preflight. [Owner review gates](owner-review-gates.md) define what the owner checks after presentation. A check that has not been run may not be reported as passed.

At each stage, record `PASS`, `FAIL`, or `NOT APPLICABLE` beside every check, with the artifact path and timestamp or beat used as evidence. `NOT APPLICABLE` needs a reason. A failure blocks presentation until the artifact is corrected or the unresolved choice is placed in front of the owner.

Murch's Rule of Six sets the craft priority inside the brief's hard constraints: emotion, story, rhythm, eye trace, two-dimensional plane, then three-dimensional space. The familiar weighting is 51, 23, 10, 7, 5, and 4 percent. Factual accuracy, preserved meaning, legal context, and the brief's fixed requirements remain hard constraints. Within those bounds, never repair a low-priority spatial issue by weakening emotion, story, or rhythm.

## Step 4: Select takes by scene

| ID and stage | Artifact | Failable check | Why |
|---|---|---|---|
| S4.1, Step 4 | Transcript and contact sheet | `FAIL` if the winning take loses on a higher brief priority, or on a higher Rule of Six priority among factually valid takes, without a recorded owner override. | Delivery and visual polish cannot quietly beat accuracy, meaning, emotion, or story. |
| S4.2, Step 4 | Transcript | `FAIL` if a proposed trim removes setup, concession, evidence, reaction, or payoff needed to make the remaining claim complete and credible. | A shorter argument can become a weaker or false argument. |
| S4.3, Step 4 | Transcript and contact sheet | `FAIL` if adjacent selected takes create an unexplained jump in delivery energy, emotional state, wardrobe, light, or camera relationship. | Performance continuity matters before frame continuity. |
| S4.4, Step 4 | Contact sheet | `FAIL` if the selected take has no clean entry or exit frame around the chosen words and the plan records neither a different cut point nor a motivated cover. | The take must support an edit, not only contain the right sentence. |
| S4.5, Step 4 | Contact sheet | `FAIL` if the strongest gesture, expression, reaction, or held look in a selected take is not marked as a protected frame before cutaway planning. | The best performance should not disappear under coverage. |

## Step 5: Author and validate the EDL

| ID and stage | Artifact | Failable check | Why |
|---|---|---|---|
| S5.1, Step 5 | EDL JSON and transcript | `FAIL` if a join changes causal order, removes a necessary qualifier, fabricates fluency, repeats a word, clips a word, or creates a sentence the speaker did not deliver in meaning. | Edit mechanics must not rewrite the speaker. |
| S5.2, Step 5 | EDL JSON and boundary frames | `FAIL` if a continuous action crosses a cut at mismatched phases, or if the cut lands on two static end poses when usable matching motion exists. | Cutting on action hides the join by carrying motion through it. |
| S5.3, Step 5 | Boundary frames | `FAIL` if consecutive views of the same subject change by less than about 30 degrees and keep nearly the same shot size, unless a deliberate jump-cut treatment is recorded. | Small angle changes read as mistakes rather than new information. |
| S5.4, Step 5 | Boundary frames | `FAIL` if a person, gaze, or moving object reverses screen direction across a cut without a neutral bridge, a re-establishing shot, or a recorded reason. | Direction reversals make the viewer rebuild the space. |
| S5.5, Step 5 | EDL JSON and boundary frames | `FAIL` if an exit and following entrance imply contradictory travel, repeat the same crossing, or reveal the subject already settled where the cut says they have just arrived. | Entrances and exits carry spatial cause across shots. |
| S5.6, Step 5 | EDL JSON and transcript | `FAIL` if a reaction appears before its cause, a payoff arrives before the setup can register, or either lands too late for the viewer to connect them, unless anticipation or delay is the stated intent. | Cause, reaction, and payoff need a readable temporal relationship. |
| S5.7, Step 5 | Cutaway plan or `PictureReplacement` cues in EDL JSON, transcript, and boundary frames | `FAIL` if unverified stock overlaps a guarded proper noun, a negative example looks desirable, or the literal picture contradicts the spoken word or headline. Run the claim rules in the [shot-map directive addendum](shot-map-density-method.md#addendum-2026-07-25--b-roll-under-a-proper-noun-is-a-claim). | A cutaway is a claim, not decoration. |
| S5.8, Step 5 | Cutaway plan or EDL JSON, contact sheet, and asset manifest | `FAIL` if a cutaway's movement, tone, or register fights the delivery without a contrast rationale; if it repeats a prior rejection reason; or if fresh stock replaces a suitable licensed client asset. | Coverage should match the performance and reuse knowledge already paid for. |

## Step 6: Render and verify the rough cut

| ID and stage | Artifact | Failable check | Why |
|---|---|---|---|
| S6.1, Step 6 | Shot map and transcript | `FAIL` if any inter-cut gap over about 2x the piece's median shot length lacks a transcript read and an explicit keep, cover, or graphic decision. Confirm suspect dark-to-dark boundaries before trusting the detector. Run the full [density method](shot-map-density-method.md). | A clean picture can still go slack. |
| S6.2, Step 6 | Shot map | `FAIL` if a shot-length outlier, a mechanically repeated cadence, or a sharp local tempo change has no recorded story, emotion, performance, or comprehension reason. | Rhythm should follow the material, not accident or a timer. |
| S6.3, Step 6 | Boundary frames | `FAIL` if a return from a cutaway lands on a blink, a mid-word mouth shape, a dead face between expressions, or the weak phase of a gesture when a nearby clean return exists. | The return frame is judged before the viewer can rationalize it. |
| S6.4, Step 6 | Boundary frames | `FAIL` if the point of attention jumps so far across a cut that the viewer must visibly search for the subject, unless disorientation is the stated intent. | Eye trace protects comprehension without demanding perfect geometry. |
| S6.5, Step 6 | EDL JSON, transcript, and boundary frames | `FAIL` if a continuity repair improves eye trace, plane, or space but weakens the stronger emotion, story, or rhythm choice without an owner decision. | The Rule of Six is a priority order, not six equal boxes. |

## Step 8: Build graphics and captions

| ID and stage | Artifact | Failable check | Why |
|---|---|---|---|
| S8.1, Step 8 | EDL JSON, transcript, and boundary frames | `FAIL` if a headline, caption, graphic, and the picture beneath it make conflicting claims at any sampled frame. Re-run S5.7 on the composite. | Type can turn an acceptable image into a false statement. |
| S8.2, Step 8 | EDL JSON and transcript | `FAIL` if a visual reveal gives away the answer before the spoken setup, misses the word or reaction it is meant to land on, or remains after its meaning has passed without a recorded reason. | Graphic timing should sharpen the beat, not compete with it. |
| S8.3, Step 8 | EDL JSON and transcript | `FAIL` if captions and emphasis type duplicate the same words, suppression drops uncovered speech, a line break changes meaning, or a fragment becomes an orphan page. | Readability includes semantic continuity, not only font size. |
| S8.4, Step 8 | EDL JSON, transcript, contact sheet, and boundary frames | `FAIL` if animation speed, amplitude, or screen occupancy fights the delivery energy, hides a protected performance, or cannot be read at the intended placement size and cue duration. | Motion graphics must serve the speaker and the viewing conditions. |

## Taste notes

These principles matter, but the current artifacts cannot make them reliable pass or fail checks.

- J-cuts and L-cuts can smooth a location change, preserve a reaction, or let the next idea pull the picture forward. The current EDL gives each clip one shared audio and picture boundary, so independent audio leads and lags are not represented and cannot be claimed as checked.
- No universal shot length produces good rhythm. A long hold can create trust or tension; a rapid sequence can create clarity or panic. S6.1 and S6.2 require evidence and intent, not a fixed tempo.
- Breaking the 30-degree rule, screen direction, or spatial continuity can be right when the emotional or story gain is stronger and the discontinuity is deliberate. Record the choice instead of pretending the lower-order rule passed.

## Shipped-edit backtest

The doctrine was backtested against four known misses and four known-good decisions from shipped client edits. Acceptance requires every miss to fail at least one check and every sound decision to remain clear.

| Case | Expected | Doctrine result | Evidence |
|---|---|---|---|
| 1. Single unbroken shots occupied 22 percent and 49 percent of runtime, including gaps under highly visual words. | Catch | `CAUGHT` by S6.1. Both gaps exceeded 2x median and lacked a keep, cover, or graphic decision on the first pass. | Blending: 10.77 seconds vs 1.94-second median. Espresso: 10.93 seconds vs 2.86-second median. |
| 2. Cello footage sat under `TOO MUCH BRASS`. | Catch | `CAUGHT` by S5.7 and S8.1. The literal instrument contradicted the headline at sampled frames. | The shipped correction uses a trumpet close-up covering the full headline window. |
| 3. Unverified stock sat under the spoken proper nouns `Peru` and `Mexico`. | Catch | `CAUGHT` by S5.7. The cutaway plan overlapped guarded origins without provenance. | The shipped correction moves all generic origin stock past 66.38 seconds. |
| 4. Stock illustrating a rejected flavour profile became the film's most appetising frame. | Catch | `CAUGHT` by S5.7 and S8.1. The picture looked positive while the argument was negative. | The shipped correction cools and desaturates the citrus frame so the picture carries the rejection. |
| 5. The 18-second single-origin concession stayed despite the 90-second target. | Do not flag | `CLEAR` under S4.2 and S6.2. Removing it would weaken credibility and argument completeness; the target was a guideline, not a hard cap. | The EDL records the rejected 62-second alternative and why the concession stays. |
| 6. Conductor stock was rejected so the founder lands on `the conductor`. | Do not flag | `CLEAR` under S5.6, S5.7, and S5.8. The founder is the payoff, the metaphor remains accurate, and the rejected asset reason is recorded. | The founder returns on the line; the stranger's conductor close-up remains unused. |
| 7. A NoteRun typographic graphic replaced weak cedar stock. | Do not flag | `CLEAR` under S5.8 and S8.1 through S8.4. The rejected clips failed tone and image accuracy; the transcript-timed graphic states only the verified tasting note. | Both cedar clips are rejected in the manifest with specific visual reasons. |
| 8. Denoise was rejected after two strengths moved inter-phrase level by only 0.25 dB. | Do not flag | `CLEAR`. No doctrine check requires treatment without a measured craft benefit, and the technical review already records the evidence. | The source floor was cafe ambience, so denoise risked artifacts without useful reduction. |

Backtest result: `8/8 PASS`. Four misses are caught. Four sound judgments remain unflagged.

## v2 candidates: programmatic enforcement

- Assert that no `PictureReplacement` interval overlaps a guarded proper noun in the transcript.
- Compute gap-vs-median windows and require a recorded keep, cover, or graphic disposition for each outlier.
- Detect caption and emphasis-window overlap that duplicates words or drops uncovered speech.
- Sample every cutaway composite and compare visible instrument, object, or sentiment labels with the transcript and headline.
- Score return-frame candidates for blinks and mouth openness, then surface nearby cleaner frames for review.
