# Video review checklist

## Editorial

- [ ] Every selected take matches the intended scene and approved meaning.
- [ ] No sentence splice changes a claim or creates a deceptive performance.
- [ ] False starts, unwanted greetings, filler, and dead air are removed without clipped words.
- [ ] Scene order is coherent and pacing fits the purpose.
- [ ] Necessary medical, legal, offer, or testimonial context remains present.
- [ ] The assembled-cut transcript matches the approved script or documented intentional deviations.

## Cut and audio

- [ ] Every cut is checked in motion and in frames immediately before and after the boundary.
- [ ] No flash frames, frozen starts, repeated frames, discontinuities, or unintended black gaps.
- [ ] Speech is intelligible and not clipped at edit points.
- [ ] Room tone changes are acceptable.
- [ ] Music and effects are licensed, intentional, and mixed below speech.
- [ ] Final loudness and true peak meet the delivery requirement.
- [ ] `av_qa.py` passed on every cut clip and every delivered file: audio and video streams within 0.1 s, every silence mapped to a planned window (end card, dip, music bed), no source sentence missing from each cut clip's transcript (the delivered file has no single source span, so it gets the word-hole check only). Silence floor 1 s for clips, 2 s above 5 minutes. An unmapped silence is a hard fail, never a note.

## Grade

- [ ] Camera input profile is known.
- [ ] Technical transform is correct before creative adjustments.
- [ ] Skin tones, whites, and brand colors remain credible.
- [ ] Highlights are not clipped and shadows retain intentional detail.
- [ ] Grade is applied to picture before ungraded logos and graphics.

## Graphics and captions

- [ ] Every cue is derived from or intentionally offset from a transcript anchor.
- [ ] Text is legible at mobile size and stays inside placement safe zones.
- [ ] Logo, CTA, disclaimer, and captions do not collide.
- [ ] Names, titles, numbers, URLs, and medical terms are verified.
- [ ] Captions match speech, remain on screen long enough, and contain no orphaned words.
- [ ] Motion is consistent with shared timing tokens and does not distract from speech.

## Technical

- [ ] Width, height, aspect ratio, FPS, duration, codecs, pixel format, and audio streams match the output spec.
- [ ] Rotation and sample aspect ratio are correct.
- [ ] The file starts promptly, seeks correctly, and has fast-start metadata when required.
- [ ] First, last, representative, cut-boundary, graphic-critical, and CTA frames were inspected.
- [ ] A motion proxy was watched before the full-resolution render.
- [ ] Each platform variant was checked independently rather than assumed from the master.

## Handoff

- [ ] Final filenames identify client, purpose, placement, version, and date.
- [ ] `final-edit.json`, transcripts, grade choice, Remotion props, verification report, and asset manifest accompany the render.
- [ ] Full output paths are reported.
- [ ] Unresolved subjective choices and known limitations are stated plainly.
