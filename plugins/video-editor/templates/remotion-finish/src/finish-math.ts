// Pure helpers for the `video-finish` composition. No remotion/react imports,
// so they can be unit-tested without a bundler or a browser.

/** The design frame every literal px value in the composition is authored for. */
export const DESIGN_WIDTH = 576;
export const DESIGN_HEIGHT = 1024;

/** Intro card hard cap. It is an overlay on frame zero, never a pre-roll. */
export const INTRO_MAX_SECONDS = 1.5;
export const INTRO_DEFAULT_SECONDS = 1.2;

/** Bottom offset (design px) every emphasis style uses while a caption page
 *  shares the frame, clear of the caption block below it. */
export const EMPHASIS_RAISED_BOTTOM = 360;

/** Uniform design-frame -> output-frame scale. */
export const overlayScale = (width: number, height: number): number => {
  const w = Number.isFinite(width) && width > 0 ? width / DESIGN_WIDTH : 1;
  const h = Number.isFinite(height) && height > 0 ? height / DESIGN_HEIGHT : 1;
  return Math.min(w, h);
};

/** Size of the overlay canvas in design px, so that scaling it by
 *  {@link overlayScale} covers the output frame exactly at any aspect ratio. */
export const overlayCanvasSize = (
  width: number,
  height: number
): { width: number; height: number; scale: number } => {
  const scale = overlayScale(width, height);
  return { width: width / scale, height: height / scale, scale };
};

/** The rounded <Sequence> window a seconds-based cue actually renders in. */
export const cueFrames = (
  start: number,
  durationSeconds: number,
  fps: number
): { from: number; durationInFrames: number } => ({
  from: Math.round(start * fps),
  durationInFrames: Math.max(1, Math.round(durationSeconds * fps)),
});

/** True when an emphasis headline shares rendered frames with any caption page,
 *  in which case the headline moves to the raised offset for its whole life.
 *  Compared in frames, not seconds, so the answer matches what is on screen
 *  after both cues are rounded onto the frame grid. */
export const emphasisSharesCaptionFrames = (
  pages: readonly { start: number; end: number }[],
  cue: { at: number; duration: number },
  fps: number
): boolean => {
  const emphasis = cueFrames(cue.at, cue.duration, fps);
  const emphasisEnd = emphasis.from + emphasis.durationInFrames;
  return pages.some((page) => {
    const caption = cueFrames(page.start, page.end - page.start, fps);
    return (
      caption.from < emphasisEnd &&
      emphasis.from < caption.from + caption.durationInFrames
    );
  });
};

/** Intro frames: capped at {@link INTRO_MAX_SECONDS}, floored so a fractional
 *  frame rate can never exceed the cap, and never longer than the picture.
 *  Returns 0 — no intro at all — when there is no picture to overlay, or when
 *  the frame rate is so low that even a single frame would outrun the cap. */
export const introDurationInFrames = (
  introCard: { logo: string; seconds?: number } | null | undefined,
  fps: number,
  baseFrames: number
): number => {
  if (!introCard || !introCard.logo) {
    return 0;
  }
  if (!Number.isFinite(fps) || fps <= 0 || baseFrames < 1) {
    return 0;
  }
  const capFrames = Math.floor(INTRO_MAX_SECONDS * fps);
  if (capFrames < 1) {
    return 0;
  }
  const requested =
    typeof introCard.seconds === "number" && introCard.seconds > 0
      ? introCard.seconds
      : INTRO_DEFAULT_SECONDS;
  const wanted = Math.max(1, Math.floor(requested * fps));
  return Math.min(wanted, capFrames, baseFrames);
};

/** Rendered duration: picture plus the optional end card. The intro card adds
 *  no frames, which is what keeps the render aligned with the programme audio
 *  muxed on afterwards. */
export const finishDurationInFrames = (
  baseDurationSeconds: number,
  endCardSeconds: number,
  fps: number
): number => Math.ceil((baseDurationSeconds + endCardSeconds) * fps);
