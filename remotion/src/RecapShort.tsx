import React from "react";
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

export interface SceneItem {
  img: string;
  video?: string;
  vfxMode?: string;
  start: number;
  end: number;
}

export interface CaptionChunk {
  text: string;
  highlightIndex: number;
  start: number;
  end: number;
  isTwist?: boolean;
}

export interface RecapProps {
  durationSec: number;
  twistStartSec: number;
  audioUrl: string;
  brandTag: string;
  scenes: SceneItem[];
  captions: CaptionChunk[];
}

export const RecapShort: React.FC<RecapProps> = ({
  durationSec,
  twistStartSec,
  audioUrl,
  brandTag,
  scenes,
  captions,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const punchFrame = Math.round(fps * 3.0);
  const punchBump = interpolate(frame, [punchFrame - 5, punchFrame, punchFrame + 12], [0, 0.045, 0.0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const t = frame / fps;

  // Zero-flash scene resolver
  let activeIdx = 0;
  for (let i = 0; i < scenes.length; i++) {
    if (t >= scenes[i].start) activeIdx = i;
  }
  const active = scenes[activeIdx] || { img: "art/scene_1.jpg", start: 0, end: durationSec };
  const localDur = Math.max(1, active.end - active.start);
  const elapsed = Math.max(0, t - active.start);
  const progress = Math.min(1, elapsed / localDur);

  const scale = activeIdx % 2 === 0 ? interpolate(progress, [0, 1], [1.03, 1.13]) : interpolate(progress, [0, 1], [1.13, 1.03]);
  const panX = activeIdx % 2 === 0 ? interpolate(progress, [0, 1], [-12, 12]) : interpolate(progress, [0, 1], [12, -12]);
  const cutFade = activeIdx > 0 && elapsed < 0.18 ? interpolate(elapsed, [0, 0.18], [0.4, 1.0]) : 1.0;

  let current = captions[0] || { text: "", highlightIndex: 0, start: 0, end: 2 };
  let capElapsed = 0.2;
  for (let i = 0; i < captions.length; i++) {
    if (t >= captions[i].start) {
      current = captions[i];
      capElapsed = Math.max(0, t - captions[i].start);
    }
  }
  const popScale = interpolate(Math.min(0.10, capElapsed), [0, 0.10], [0.92, 1.0]);
  const words = (current.text || "").split(" ").filter(Boolean);

  return (
    <AbsoluteFill style={{ backgroundColor: "#060608", fontFamily: "DejaVu Sans, sans-serif", overflow: "hidden" }}>
      <Audio src={staticFile(audioUrl)} />
      <AbsoluteFill style={{ opacity: cutFade }}>
        {active.video ? (
          scenes.map((sc, idx) => {
            if (!sc.video) return null;
            const fromF = Math.max(0, Math.round(sc.start * fps));
            const durF = Math.max(1, Math.round((sc.end - sc.start) * fps));
            return (
              <Sequence key={`ai-vid-${idx}`} from={fromF} durationInFrames={durF}>
                <OffthreadVideo
                  src={staticFile(sc.video)}
                  muted
                  style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    transform: `scale(${1.02 + punchBump})`,
                    filter: "contrast(1.08) saturate(1.06)",
                  }}
                />
              </Sequence>
            );
          })
        ) : (
          <Img
            src={staticFile(active.img)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${scale + punchBump}) translate(${panX + Math.sin(frame * 0.14) * 3.5}px, ${Math.cos(frame * 0.11) * 2.5}px)`,
              filter: "contrast(1.10) saturate(1.06)",
            }}
          />
        )}
      </AbsoluteFill>

      {/* Subtle Cinema Top/Bottom Vignette */}
      <AbsoluteFill style={{ background: "linear-gradient(to bottom, rgba(0,0,0,0.45) 0%, rgba(0,0,0,0.0) 22%, rgba(0,0,0,0.05) 68%, rgba(0,0,0,0.82) 100%)" }} />

      {/* Subtle Top Channel Watermark (like @MovieAnalyst) */}
      <div style={{ position: "absolute", top: 88, width: "100%", textAlign: "center", color: "rgba(255,255,255,0.68)", fontSize: 26, fontWeight: 700, letterSpacing: 2.5, textShadow: "0 2px 10px rgba(0,0,0,0.9)" }}>
        {brandTag}
      </div>

      {/* Exact @MovieAnalyst Style Bold White + Red Highlighted Captions */}
      <div
        style={{
          position: "absolute",
          bottom: 350,
          left: 48,
          right: 48,
          textAlign: "center",
          transform: `scale(${popScale})`,
        }}
      >
        <div
          style={{
            display: "inline-block",
            padding: "12px 24px",
            borderRadius: 14,
            backgroundColor: "rgba(0, 0, 0, 0.45)",
          }}
        >
          {words.map((w, wi) => {
            const isHi = wi === current.highlightIndex || (t >= twistStartSec && wi === words.length - 1);
            return (
              <span
                key={wi}
                style={{
                  color: isHi ? "#FF2E38" : "#FFFFFF",
                  fontSize: 60,
                  fontWeight: 900,
                  textTransform: "uppercase",
                  marginRight: wi < words.length - 1 ? 14 : 0,
                  WebkitTextStroke: "2px rgba(0,0,0,0.95)",
                  textShadow: "0 6px 18px rgba(0,0,0,0.98)",
                }}
              >
                {w}
              </span>
            );
          })}
        </div>
      </div>

      <div style={{ position: "absolute", bottom: 0, left: 0, height: 7, width: `${Math.min(100, (t / Math.max(1, durationSec)) * 100)}%`, backgroundColor: "#FF2E38" }} />
    </AbsoluteFill>
  );
};
