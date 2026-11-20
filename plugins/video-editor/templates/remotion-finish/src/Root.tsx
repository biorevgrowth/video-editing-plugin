import React from "react";
import { Composition } from "remotion";
import {
  VideoFinish,
  videoFinishSchema,
  calculateVideoFinishMetadata,
} from "./components/VideoFinish";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* Generic finishing kit for any talking-head vertical video.
          Props: pages from the video-editing skill's captions_pages.py + brand tokens.
          Registered with placeholder defaults; real runs pass --props. */}
      <Composition
        id="video-finish"
        component={VideoFinish}
        schema={videoFinishSchema}
        calculateMetadata={calculateVideoFinishMetadata}
        durationInFrames={300}
        fps={30}
        width={576}
        height={1024}
        defaultProps={{
          baseVideo: "sample/base.mp4",
          width: 576,
          height: 1024,
          fps: 30,
          baseDurationSeconds: 10,
          brand: {
            accent: "#3B82F6",
            text: "#FFFFFF",
            textSoft: "#D6E2F5",
            background: "#0B0F14",
          },
          timing: {
            revealFrames: 13,
            overlayOutFrames: 8,
            emphasisDelayFrames: 3,
          },
          pages: [
            {
              text: "video finish",
              start: 0.5,
              end: 1.6,
              tokens: [
                { text: "video", start: 0.5, end: 1.0 },
                { text: "finish", start: 1.0, end: 1.5 },
              ],
            },
          ],
          emphasis: [{ text: "FINISHING KIT", at: 3, duration: 2 }],
          emphasisStyle: "chip" as const,
          lowerThird: null,
          introCard: null,
          endCard: null,
          progressBar: true,
        }}
      />
    </>
  );
};
