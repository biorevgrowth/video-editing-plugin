import React from "react";
import {
  AbsoluteFill,
  Sequence,
  OffthreadVideo,
  staticFile,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { z } from "zod";
import { loadFont } from "@remotion/google-fonts/Inter";
import { loadFont as loadAnton } from "@remotion/google-fonts/Anton";
import { loadFont as loadFraunces } from "@remotion/google-fonts/Fraunces";
import type { CalculateMetadataFunction } from "remotion";

const { fontFamily } = loadFont();
const { fontFamily: antonFamily } = loadAnton();
const { fontFamily: frauncesFamily } = loadFraunces();

// Brand-agnostic finishing kit for any talking-head vertical video:
// word-highlight captions + emphasis headlines + optional lower-third +
// optional end card + progress bar, all transcript/props-driven.
// Generic finishing composition for any talking-head vertical video.
// Caption pages come from the video-editing skill's captions_pages.py.

const tokenSchema = z.object({
  text: z.string(),
  start: z.number(),
  end: z.number(),
});

const pageSchema = z.object({
  text: z.string(),
  start: z.number(),
  end: z.number(),
  tokens: z.array(tokenSchema),
});

export const videoFinishSchema = z.object({
  baseVideo: z.string(),
  width: z.number(),
  height: z.number(),
  fps: z.number(),
  baseDurationSeconds: z.number(),
  brand: z.object({
    accent: z.string(),      // highlight + accent rails
    text: z.string(),        // primary caption color (usually white)
    textSoft: z.string(),    // secondary text
    background: z.string(),  // dark surface for chips/end card
  }),
  timing: z.object({
    revealFrames: z.number(),
    overlayOutFrames: z.number(),
    emphasisDelayFrames: z.number(),
  }),
  pages: z.array(pageSchema),
  emphasis: z.array(
    z.object({ text: z.string(), at: z.number(), duration: z.number() })
  ),
  emphasisStyle: z.enum(["chip", "editorial", "impact"]),
  lowerThird: z
    .object({
      name: z.string(),
      title: z.string(),
      inAt: z.number(),
      outAt: z.number(),
    })
    .nullable(),
  endCard: z
    .object({
      logo: z.string(),
      url: z.string(),
      seconds: z.number(),
    })
    .nullable(),
  progressBar: z.boolean(),
});

export type VideoFinishProps = z.infer<typeof videoFinishSchema>;

export const calculateVideoFinishMetadata: CalculateMetadataFunction<
  VideoFinishProps
> = ({ props }) => {
  const endSeconds = props.endCard ? props.endCard.seconds : 0;
  return {
    durationInFrames: Math.ceil(
      (props.baseDurationSeconds + endSeconds) * props.fps
    ),
    width: props.width,
    height: props.height,
    fps: props.fps,
  };
};

// ---------- Captions ----------

const CaptionPage: React.FC<{
  page: z.infer<typeof pageSchema>;
  brand: VideoFinishProps["brand"];
  timing: VideoFinishProps["timing"];
}> = ({ page, brand, timing }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const absoluteTime = page.start + frame / fps;
  const pop = spring({
    frame,
    fps,
    config: { damping: 200 },
    durationInFrames: timing.revealFrames,
  });
  return (
    <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center" }}>
      <div
        style={{
          marginBottom: 176,
          transform: `scale(${0.92 + 0.08 * pop})`,
          opacity: pop,
          fontFamily,
          fontWeight: 800,
          fontSize: 38,
          textAlign: "center",
          maxWidth: 520,
          lineHeight: 1.15,
          textShadow:
            "0 2px 6px rgba(0,0,0,0.85), 0 0 2px rgba(0,0,0,0.9), 0 0 12px rgba(0,0,0,0.5)",
          whiteSpace: "pre-wrap",
        }}
      >
        {page.tokens.map((token, i) => {
          const isActive =
            token.start <= absoluteTime && token.end > absoluteTime;
          return (
            <span
              key={`${token.start}-${i}`}
              style={{ color: isActive ? brand.accent : brand.text }}
            >
              {token.text}
              {i < page.tokens.length - 1 ? " " : ""}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

// ---------- Emphasis (headline replaces the caption at its beat) ----------

const EmphasisPop: React.FC<{
  text: string;
  durationInFrames: number;
  brand: VideoFinishProps["brand"];
  timing: VideoFinishProps["timing"];
  variant: VideoFinishProps["emphasisStyle"];
}> = ({ text, durationInFrames, brand, timing, variant }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({
    frame: frame - timing.emphasisDelayFrames,
    fps,
    config: { damping: 200 },
    durationInFrames: timing.revealFrames + 4,
  });
  const fadeOut = interpolate(
    frame,
    [durationInFrames - timing.overlayOutFrames, durationInFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  if (variant === "chip") {
    return (
      <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center" }}>
        <div
          style={{
            marginBottom: 168,
            opacity: Math.min(enter, fadeOut),
            transform: `translateY(${(1 - enter) * 26}px)`,
            display: "flex",
            alignItems: "center",
            backgroundColor: brand.background + "e0",
            borderRadius: 10,
            padding: "14px 26px 14px 20px",
            boxShadow: "0 6px 24px rgba(0,0,0,0.45)",
          }}
        >
          <div
            style={{
              width: 5,
              alignSelf: "stretch",
              backgroundColor: brand.accent,
              borderRadius: 3,
              marginRight: 16,
              transform: `scaleY(${enter})`,
            }}
          />
          <div
            style={{
              fontFamily,
              fontWeight: 800,
              fontSize: 40,
              letterSpacing: 3,
              color: brand.textSoft,
            }}
          >
            {text}
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  if (variant === "editorial") {
    const rule = spring({
      frame: frame - timing.emphasisDelayFrames - 4,
      fps,
      config: { damping: 200 },
      durationInFrames: timing.revealFrames + 6,
    });
    return (
      <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center" }}>
        <div
          style={{
            marginBottom: 160,
            opacity: Math.min(enter, fadeOut),
            transform: `translateY(${(1 - enter) * 20}px)`,
            textAlign: "center",
          }}
        >
          <div
            style={{
              fontFamily: frauncesFamily,
              fontStyle: "italic",
              fontWeight: 600,
              fontSize: 52,
              color: brand.textSoft,
              lineHeight: 1.05,
              textShadow:
                "0 2px 10px rgba(0,0,0,0.85), 0 0 30px rgba(0,0,0,0.5)",
              textTransform: "lowercase",
            }}
          >
            {text}
          </div>
          <div
            style={{
              height: 4,
              width: 180,
              margin: "12px auto 0",
              backgroundColor: brand.accent,
              transform: `scaleX(${rule})`,
              borderRadius: 2,
            }}
          />
        </div>
      </AbsoluteFill>
    );
  }

  const rise = interpolate(enter, [0, 1], [64, 0]);
  return (
    <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center" }}>
      <div
        style={{
          marginBottom: 166,
          overflow: "hidden",
          paddingBottom: 6,
          opacity: fadeOut,
        }}
      >
        <div
          style={{
            fontFamily: antonFamily,
            fontSize: 64,
            letterSpacing: 1,
            color: brand.accent,
            transform: `translateY(${rise}px)`,
            textShadow: "0 3px 12px rgba(0,0,0,0.85), 0 0 4px rgba(0,0,0,0.8)",
            WebkitTextStroke: `1px ${brand.background}99`,
          }}
        >
          {text}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ---------- Lower third ----------

const LowerThird: React.FC<{
  lt: NonNullable<VideoFinishProps["lowerThird"]>;
  durationInFrames: number;
  brand: VideoFinishProps["brand"];
  timing: VideoFinishProps["timing"];
}> = ({ lt, durationInFrames, brand, timing }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const slide = spring({
    frame,
    fps,
    config: { damping: 200 },
    durationInFrames: timing.revealFrames + 8,
  });
  const out = interpolate(
    frame,
    [durationInFrames - timing.overlayOutFrames, durationInFrames],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );
  const x = interpolate(slide, [0, 1], [-320, 0]) - out * 340;
  return (
    <div
      style={{
        position: "absolute",
        top: 152,
        left: 0,
        transform: `translateX(${x}px)`,
        display: "flex",
        alignItems: "stretch",
      }}
    >
      <div style={{ width: 6, backgroundColor: brand.accent }} />
      <div
        style={{
          backgroundColor: brand.background + "c7",
          padding: "10px 18px 12px 14px",
          borderTopRightRadius: 6,
          borderBottomRightRadius: 6,
        }}
      >
        <div
          style={{
            fontFamily,
            fontWeight: 800,
            fontSize: 26,
            color: brand.text,
            letterSpacing: 1,
          }}
        >
          {lt.name}
        </div>
        <div
          style={{
            fontFamily,
            fontWeight: 500,
            fontSize: 16,
            color: brand.textSoft,
            marginTop: 2,
          }}
        >
          {lt.title}
        </div>
      </div>
    </div>
  );
};

// ---------- End card ----------

const EndCard: React.FC<{
  card: NonNullable<VideoFinishProps["endCard"]>;
  brand: VideoFinishProps["brand"];
}> = ({ card, brand }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const logoIn = spring({
    frame,
    fps,
    config: { damping: 200 },
    durationInFrames: 22,
  });
  const urlIn = spring({
    frame: frame - 10,
    fps,
    config: { damping: 200 },
    durationInFrames: 20,
  });
  return (
    <AbsoluteFill
      style={{
        backgroundColor: brand.background,
        justifyContent: "center",
        alignItems: "center",
      }}
    >
      <img
        src={staticFile(card.logo)}
        style={{
          width: 440,
          transform: `scale(${0.85 + 0.15 * logoIn})`,
          opacity: logoIn,
        }}
      />
      <div
        style={{
          fontFamily,
          fontWeight: 500,
          fontSize: 26,
          color: brand.textSoft,
          marginTop: 34,
          opacity: urlIn,
          transform: `translateY(${(1 - urlIn) * 24}px)`,
        }}
      >
        {card.url}
      </div>
    </AbsoluteFill>
  );
};

// ---------- Main ----------

export const VideoFinish: React.FC<VideoFinishProps> = (props) => {
  const { fps } = useVideoConfig();
  const baseFrames = Math.round(props.baseDurationSeconds * fps);

  return (
    <AbsoluteFill style={{ backgroundColor: props.brand.background }}>
      <Sequence durationInFrames={baseFrames}>
        <OffthreadVideo
          src={staticFile(props.baseVideo)}
          muted
          style={{ width: "100%", height: "100%" }}
        />
      </Sequence>

      {props.pages.map((page, i) => {
        // The emphasis headline replaces the caption at its beat — never both.
        const clash = props.emphasis.some(
          (e) => page.start < e.at + e.duration && page.end > e.at
        );
        if (clash) {
          return null;
        }
        const from = Math.round(page.start * fps);
        const dur = Math.max(Math.round((page.end - page.start) * fps), 1);
        return (
          <Sequence key={`cap-${i}`} from={from} durationInFrames={dur}>
            <CaptionPage page={page} brand={props.brand} timing={props.timing} />
          </Sequence>
        );
      })}

      {props.emphasis.map((e, i) => {
        const from = Math.round(e.at * fps);
        const dur = Math.round(e.duration * fps);
        return (
          <Sequence key={`emp-${i}`} from={from} durationInFrames={dur}>
            <EmphasisPop
              text={e.text}
              durationInFrames={dur}
              brand={props.brand}
              timing={props.timing}
              variant={props.emphasisStyle}
            />
          </Sequence>
        );
      })}

      {props.lowerThird ? (
        <Sequence
          from={Math.round(props.lowerThird.inAt * fps)}
          durationInFrames={Math.round(
            (props.lowerThird.outAt - props.lowerThird.inAt) * fps
          )}
        >
          <LowerThird
            lt={props.lowerThird}
            durationInFrames={Math.round(
              (props.lowerThird.outAt - props.lowerThird.inAt) * fps
            )}
            brand={props.brand}
            timing={props.timing}
          />
        </Sequence>
      ) : null}

      {props.progressBar ? (
        <Sequence durationInFrames={baseFrames}>
          <ProgressBar
            baseDurationSeconds={props.baseDurationSeconds}
            brand={props.brand}
          />
        </Sequence>
      ) : null}

      {props.endCard ? (
        <Sequence
          from={baseFrames}
          durationInFrames={Math.ceil(props.endCard.seconds * fps)}
        >
          <EndCard card={props.endCard} brand={props.brand} />
        </Sequence>
      ) : null}
    </AbsoluteFill>
  );
};

const ProgressBar: React.FC<{
  baseDurationSeconds: number;
  brand: VideoFinishProps["brand"];
}> = ({ baseDurationSeconds, brand }) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const progress = Math.min(frame / fps / baseDurationSeconds, 1);
  return (
    <div
      style={{
        position: "absolute",
        top: 0,
        left: 0,
        height: 5,
        width: width * progress,
        backgroundColor: brand.accent,
        opacity: 0.9,
      }}
    />
  );
};
