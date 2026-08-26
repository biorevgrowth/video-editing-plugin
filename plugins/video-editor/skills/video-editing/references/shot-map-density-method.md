# A shot map measures density, not just defects

## What Happened

Two client founder videos were delivered technically clean: verified loudness, zero-drift
frame counts, caption text character-identical to the transcript, colour tagged, faststart
confirmed. The owner scored the work 7/10 — "several opportunities to add visuals but skipped them."

Shot detection had been run on both sources at the start. It was used to establish that
neither had a black placeholder slate or dead air, and then set aside. The gap data was
already sitting in the output and was never interrogated. Measured afterwards against each
video's own cutting rhythm:

- Video A: **22% of runtime** on a single unbroken shot; median shot 1.94 s; worst stretch 10.77 s
- Video B: **49% of runtime** on a single unbroken shot; median shot 2.86 s; worst stretch 10.93 s

The VO under those stretches named the most visualisable material in either piece — "roasted
nuts, brown spice", "coffees from Peru... Mexico", "cinnamon, the nutmeg", "cedar on the back
end". And Video B's largest gap sat directly under "a musical composure with way too much
brass", while orchestra footage already licensed for that same client on a previous video sat
unused on disk the entire time.

## What to Do

1. **Compute gap-vs-median, always.** After any shot detection, derive the median shot length
   and flag every inter-cut gap exceeding roughly 2x it. That ratio, not an absolute number of
   seconds, is what identifies slack — a 4 s hold is fine in a 3 s-median piece and terrible in
   a 1.5 s-median one.
2. **Read the transcript under every flagged gap before deciding it is fine.** The words being
   spoken over a locked shot are the brief for what should be on screen there. Named concrete
   nouns (origins, flavours, ingredients, numbers) are explicit visual requests.
3. **Inventory already-licensed assets before concluding nothing is available.** Check the
   client's prior project folders, asset manifests, and sound/music libraries first. Assets
   bought for a previous cut are free, on-brand, and already cleared.
4. **Read prior manifests' rejection notes before sourcing new stock.** They encode a screening
   filter that already cost someone time (e.g. "bright white-wall background clashed with the
   dark warm palette" correctly predicted a later rejection of a different clip for the same
   reason).
5. **Where stock is weak, build a graphic instead.** A mediocre cutaway is worse than none. A
   transcript-timed typographic build is often the stronger answer and is reusable.
6. **State density as a measured before/after.** "22% → 0%, 40 shots → 48, median unchanged at
   1.93 s" is a claim that can be checked. "Added some b-roll" is not.

## What to Avoid

- Treating "no defects found" as "the work is good." An analysis that only answers *is it
  broken?* has answered half the question. Every diagnostic run should be asked the quality
  question too before its output is set aside.
- Reporting a slack percentage straight from scene detection without sanity-checking it.
  Scene detection under-reports dark-to-dark transitions. On one verification pass a window
  flagged as 5.3 s of slack actually contained three real cuts — frame luminance across it ran
  117 → 32 → 27 → 68 → 67 → 115. Confirm with `signalstats` YAVG before believing the number.
- Letting an intention stated during analysis evaporate before delivery. The espresso SFX in
  this job were noted as an opportunity early, then silently dropped. If it is worth naming,
  it is worth putting on a list.

## Generalisation beyond video

The failure mode is not about editing. It is running a diagnostic, getting a clean bill of
health, and stopping — when the same data would have answered a more valuable question. Applies
to site audits (no errors ≠ fast), content review (no violations ≠ persuasive), and data pulls
(no anomalies ≠ nothing to act on).

## Addendum 2026-07-25 — b-roll under a proper noun is a claim

Densifying a cut introduced a second failure the same gates missed. Stock clips were placed under
the spoken words "Peru" and "Mexico", and a stock clip illustrating a REJECTED flavour profile was
the most appetising frame in the film. Both passed a visual review that asked *does this look good
and land on the word* and never asked *does this assert something false*.

Rules that follow:

1. **A cutaway under a proper noun asserts provenance.** Never place unverified stock under a named
   origin, person, facility, or date. Either move it clear of the word or use footage you can source.
   Worth a programmatic gate: assert no picture replacement overlaps a guarded proper noun.
2. **A cutaway illustrating a negative must look negative.** Captions cannot carry the negation —
   at 2-3 words per page, only 30% of one cue had a negation word on screen and the rest read
   "we go for." over the thing being rejected. Mark it in the picture (desaturate, cool, flatten),
   not in the text.
3. **Check the image against the word, not just the timing.** Cellos shipped under a headline
   reading TOO MUCH BRASS because the clip was chosen for palette and the instrument family was
   never checked.
4. **Accuracy outranks density.** Fixing the origin problem handed back 4.4s of slack in one video.
   That is the correct trade; a denser cut that implies something false is worse than a slower
   honest one.
