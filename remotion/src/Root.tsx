import React from "react";
import { Composition } from "remotion";
import { RecapShort, RecapProps } from "./RecapShort";

const defaultProps: RecapProps = {
  durationSec: 44,
  twistStartSec: 38,
  audioUrl: "mixed_audio.mp3",
  brandTag: "FlickMind",
  scenes: [{ img: "art/scene_1.jpg", start: 0, end: 44 }],
  captions: [{ text: "HE NOTICED ONE CLUE", highlightIndex: 3, start: 0, end: 2.0, isTwist: false }],
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="RecapShort"
      component={RecapShort}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={1320}
      defaultProps={defaultProps}
      calculateMetadata={({ props }) => ({
        durationInFrames: Math.max(300, Math.ceil((props.durationSec || 44) * 30)),
      })}
    />
  );
};
