# Remotion graphics contract

Use Remotion after picture lock for programmed graphics, captions, and delivery variants. Keep the FFmpeg picture cut as the base layer so take choices remain independent of visual treatment.

## Required knowledge sequence

1. Inspect the target project's `package.json` and lockfile for the installed Remotion version.
2. Read the `remotion-best-practices` skill installed by `/video-editor:video-setup` completely.
3. Read only the relevant Remotion rules, including `compositions`, `calculate-metadata`, `parameters`, `assets`, `videos`, `sequencing`, `timing`, `transitions`, `fonts`, `measuring-text`, and `subtitles` when applicable.
4. Resolve `Remotion` through Context7 and query `/remotion-dev/remotion` for any current API or renderer behavior being introduced or changed.
5. Prefer the installed version and official documentation over remembered syntax.
6. Render a focused proof before building the full sequence.

## Composition contract

Use a single externally validated props object resembling:

```ts
type FinalEditProps = {
  videoSrc: string;
  durationSeconds: number;
  width: number;
  height: number;
  fps: number;
  client: {
    logoSrc?: string;
    colors: Record<string, string>;
    fonts: Record<string, string>;
    safeZone: {top: number; right: number; bottom: number; left: number};
  };
  timing: {
    revealFrames: number;
    staggerFrames: number;
    overlayInFrames: number;
    overlayOutFrames: number;
    emphasisDelayFrames: number;
  };
  cues: Array<{
    id: string;
    component: string;
    at: number;
    duration: number;
    props: Record<string, unknown>;
  }>;
};
```

Use a Zod object as the top-level schema. In `calculateMetadata`, derive:

- `durationInFrames = Math.ceil(durationSeconds * fps)`
- `width`, `height`, and `fps` from the placement-resolved props
- transformed and validated props
- deterministic `defaultOutName`
- the intended default codec when appropriate

## Base video

- Put local media in `public/` and use `staticFile()`.
- Render the base picture with `<Video>` from `@remotion/media`.
- Do not use native `<video>` or CSS background video.
- Match the composition dimensions with a deliberate contain or cover treatment.
- Probe media before render. Do not assume browser decode support.

## Cue rendering

Convert seconds to frames at the composition FPS:

```ts
const from = Math.round(cue.at * fps);
const durationInFrames = Math.max(1, Math.round(cue.duration * fps));
```

Render each cue in a `<Sequence>` with a stable key and `premountFor={fps}`. Map `component` through an explicit registry. Reject unknown component names.

Use `useCurrentFrame()` inside the cue component, where frame zero is the cue's local start. Use clamped `interpolate()` values or deliberate `spring()` configurations. Respect the shared timing tokens.

## Text and captions

- Load fonts before measurement or render.
- Use `fitText`, `measureText`, or `fillTextBox` for variable copy.
- Validate safe zones at every placement size.
- Normalize captions to the Remotion `Caption` type.
- Keep caption timing in milliseconds and convert only at the component boundary.
- Check caption contrast, line length, line count, reading speed, and collision with platform UI.

## Rendering

- Bundle once and reuse the bundle for all variants.
- Pass the same input props to `selectComposition` and `renderMedia`.
- Render stills for critical frames before a motion proxy.
- Use the render report to record composition ID, props hash, dimensions, FPS, duration, codec, output path, and Remotion version.
- Treat a successful process exit as necessary but insufficient; complete visual and technical QA.
