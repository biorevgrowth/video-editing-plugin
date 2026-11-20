// Regression tests for the pure logic behind the finishing behaviours:
// resolution scaling, caption/emphasis coexistence, and the intro-card cap.
// Run with: npx tsx --test tests/finish-math.test.ts

import assert from "node:assert/strict";
import test from "node:test";
import {
  DESIGN_HEIGHT,
  DESIGN_WIDTH,
  EMPHASIS_RAISED_BOTTOM,
  INTRO_MAX_SECONDS,
  cueFrames,
  emphasisSharesCaptionFrames,
  finishDurationInFrames,
  introDurationInFrames,
  overlayCanvasSize,
  overlayScale,
} from "../src/finish-math";

// ---------- 1. Size typography and layout from the output resolution ----------

test("design resolution renders at scale 1 (576x1024 appearance retained)", () => {
  assert.equal(overlayScale(DESIGN_WIDTH, DESIGN_HEIGHT), 1);
  const canvas = overlayCanvasSize(DESIGN_WIDTH, DESIGN_HEIGHT);
  assert.deepEqual(canvas, {
    width: DESIGN_WIDTH,
    height: DESIGN_HEIGHT,
    scale: 1,
  });
});

test("1080x1920 is the same design at 1.875x", () => {
  const canvas = overlayCanvasSize(1080, 1920);
  assert.equal(canvas.scale, 1.875);
  // Canvas stays in design px, so every literal px style keeps its proportion.
  assert.equal(canvas.width, DESIGN_WIDTH);
  assert.equal(canvas.height, DESIGN_HEIGHT);
  // ...and covers the output frame exactly once scaled.
  assert.equal(canvas.width * canvas.scale, 1080);
  assert.equal(canvas.height * canvas.scale, 1920);
});

test("off-aspect output keeps type inside the frame and still covers it", () => {
  const canvas = overlayCanvasSize(1080, 1350);
  assert.equal(canvas.scale, 1350 / DESIGN_HEIGHT);
  assert.ok(canvas.width > DESIGN_WIDTH);
  assert.equal(Math.round(canvas.width * canvas.scale), 1080);
  assert.equal(Math.round(canvas.height * canvas.scale), 1350);
});

test("non-positive or missing dimensions fall back to scale 1", () => {
  assert.equal(overlayScale(0, 0), 1);
  assert.equal(overlayScale(Number.NaN, 1920), 1);
});

// ---------- 2. Captions stay visible under an emphasis headline ----------

const page = (start: number, end: number) => ({ start, end });

test("a headline sharing a beat with a caption page is raised, not swapped", () => {
  const pages = [page(0.4, 2.4), page(2.5, 4.2)];
  assert.equal(
    emphasisSharesCaptionFrames(pages, { at: 1.2, duration: 2.0 }, 30),
    true
  );
});

test("a headline in a caption gap keeps its own lower offset", () => {
  const pages = [page(0.4, 2.4), page(5.0, 6.0)];
  assert.equal(
    emphasisSharesCaptionFrames(pages, { at: 3.0, duration: 1.5 }, 30),
    false
  );
});

test("frame windows that only touch are not a clash", () => {
  const pages = [page(0.4, 2.4)]; // frames [12, 72)
  assert.deepEqual(cueFrames(0.4, 2.0, 30), { from: 12, durationInFrames: 60 });
  assert.equal(
    emphasisSharesCaptionFrames(pages, { at: 2.4, duration: 1 }, 30),
    false
  );
  assert.equal(
    emphasisSharesCaptionFrames(pages, { at: -1, duration: 1.4 }, 30),
    false
  );
});

test("overlap is decided on the rounded frame grid, not on raw seconds", () => {
  // Seconds say no clash (page ends 0.54, headline starts 0.545) but both cues
  // round onto frame 16, where the caption is still on screen.
  const pages = [page(0.02, 0.54)]; // frames [1, 17)
  assert.deepEqual(cueFrames(0.02, 0.52, 30), { from: 1, durationInFrames: 16 });
  assert.deepEqual(cueFrames(0.545, 1, 30), { from: 16, durationInFrames: 30 });
  assert.equal(
    emphasisSharesCaptionFrames(pages, { at: 0.545, duration: 1 }, 30),
    true
  );

  // And the reverse: seconds overlap, frames do not, so no needless raise.
  const touching = [page(0, 1.0)]; // frames [0, 30)
  assert.deepEqual(cueFrames(0.995, 1, 30), { from: 30, durationInFrames: 30 });
  assert.equal(
    emphasisSharesCaptionFrames(touching, { at: 0.995, duration: 1 }, 30),
    false
  );
});

test("a sub-frame cue still occupies one frame when checked for clashes", () => {
  assert.deepEqual(cueFrames(1, 0.001, 30), { from: 30, durationInFrames: 1 });
  assert.equal(
    emphasisSharesCaptionFrames([page(0.9, 1.1)], { at: 1, duration: 0.001 }, 30),
    true
  );
});

test("the raised offset clears the caption block below it", () => {
  const captionBottom = 176; // CaptionPage marginBottom, design px
  const threeLinesOfCaption = Math.ceil(38 * 1.15 * 3); // worst-case page height
  assert.ok(EMPHASIS_RAISED_BOTTOM > captionBottom + threeLinesOfCaption);
});

// ---------- 3. Optional intro card, capped and never a pre-roll ----------

test("no intro card when the prop is absent, null, or has no logo", () => {
  assert.equal(introDurationInFrames(undefined, 30, 300), 0);
  assert.equal(introDurationInFrames(null, 30, 300), 0);
  assert.equal(introDurationInFrames({ logo: "" }, 30, 300), 0);
});

test("intro length defaults sensibly and is capped at 1.5s", () => {
  assert.equal(introDurationInFrames({ logo: "l.png" }, 30, 300), 36); // 1.2s
  assert.equal(
    introDurationInFrames({ logo: "l.png", seconds: 1.0 }, 30, 300),
    30
  );
  assert.equal(
    introDurationInFrames({ logo: "l.png", seconds: 6 }, 30, 300),
    45 // 1.5s, not 6s
  );
});

test("the cap holds at a fractional frame rate (floor, never over 1.5s)", () => {
  const fps = 30000 / 1001;
  const frames = introDurationInFrames({ logo: "l.png", seconds: 2 }, fps, 300);
  assert.equal(frames, 44);
  assert.ok(frames / fps <= INTRO_MAX_SECONDS);
});

test("intro never outlasts the picture and is never zero-length", () => {
  assert.equal(introDurationInFrames({ logo: "l.png" }, 30, 12), 12);
  assert.equal(
    introDurationInFrames({ logo: "l.png", seconds: 0.01 }, 30, 300),
    1
  );
});

test("no intro when there is no picture to overlay", () => {
  assert.equal(introDurationInFrames({ logo: "l.png" }, 30, 0), 0);
  assert.equal(introDurationInFrames({ logo: "l.png" }, 0, 300), 0);
  assert.equal(introDurationInFrames({ logo: "l.png" }, Number.NaN, 300), 0);
});

test("no intro when one frame would already outrun the 1.5s cap", () => {
  assert.equal(introDurationInFrames({ logo: "l.png", seconds: 1.5 }, 0.5, 10), 0);
  // Boundary: at 1 frame per 1.5s exactly, a single-frame intro is still legal.
  const fps = 2 / 3;
  const frames = introDurationInFrames({ logo: "l.png" }, fps, 10);
  assert.equal(frames, 1);
  assert.ok(frames / fps <= INTRO_MAX_SECONDS);
});

test("intro adds no frames: duration is picture plus end card only", () => {
  // Same formula the composition's calculateMetadata uses; it has no intro
  // input, so an intro cannot shift timestamps or add leading silence.
  assert.equal(finishDurationInFrames(10, 0, 30), 300);
  assert.equal(finishDurationInFrames(10, 2.5, 30), 375);
  assert.equal(finishDurationInFrames(9.98, 0, 30000 / 1001), 300);
});
