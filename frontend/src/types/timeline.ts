/**
 * Single-hotspot step interaction & Framer Motion SVG layer timeline contracts.
 * Strictly aligned with `backend/app/schemas/timeline.py`.
 */

export type StepInteractionPhase =
  | "generating"
  | "awaiting_action"
  | "playing"
  | "paused"
  | "completed";

export type PlaybackSpeed = 0.75 | 1 | 1.5;

export interface HotspotAnchor {
  x: number;
  y: number;
  radius: number;
}

export interface StepHotspot {
  targetLayerId: string;
  label: string;
  anchor: HotspotAnchor;
  highlightColor: string;
}

export interface LayerKeyframe {
  /** Normalized progress in [0.0, 1.0] */
  at: number;
  x: number;
  y: number;
  rotate: number;
  scale: number;
  opacity: number;
}

export type TrackEasing = "linear" | "easeIn" | "easeOut" | "easeInOut";

export interface LayerAnimationTrack {
  layerId: string;
  keyframes: LayerKeyframe[];
  ease: TrackEasing;
}

export interface AmbientLayerLoop {
  layerId: string;
  loopType: "pulse" | "float";
  scaleRange: [number, number];
  opacityRange: [number, number];
  periodSec: number;
}

export interface StepTimeline {
  stepIndex: number;
  canvasWidth: number;
  canvasHeight: number;
  defaultDurationSec: number;
  ambientLayers: AmbientLayerLoop[];
  hotspot: StepHotspot;
  tracks: LayerAnimationTrack[];
}
