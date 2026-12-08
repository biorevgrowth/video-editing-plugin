import { Config } from "@remotion/cli/config";

Config.setVideoImageFormat("png");

// The base video is muted and the dialogue is muxed in later, so the
// composition has no audio. Keep the silent audio track in the render anyway:
// Remotion 4.0.549 omits it by default, 4.0.438 wrote it.
Config.setEnforceAudioTrack(true);
