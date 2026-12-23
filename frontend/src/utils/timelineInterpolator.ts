import type { LayerAnimationTrack, LayerKeyframe, TrackEasing } from "../types/timeline";

export interface InterpolatedTransform {
  x: number;
  y: number;
  rotate: number;
  scale: number;
  opacity: number;
}

export const IDENTITY_TRANSFORM: InterpolatedTransform = {
  x: 0,
  y: 0,
  rotate: 0,
  scale: 1,
  opacity: 1,
};

export function clamp01(value: number): number {
  if (Number.isNaN(value) || value <= 0) return 0;
  if (value >= 1) return 1;
  return value;
}

export function applyTrackEasing(t: number, ease: TrackEasing): number {
  const u = clamp01(t);
  switch (ease) {
    case "linear":
      return u;
    case "easeIn":
      return u * u;
    case "easeOut":
      return 1 - (1 - u) * (1 - u);
    case "easeInOut":
    default:
      return u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
  }
}

function keyframeToTransform(kf: LayerKeyframe): InterpolatedTransform {
  return {
    x: kf.x ?? 0,
    y: kf.y ?? 0,
    rotate: kf.rotate ?? 0,
    scale: kf.scale ?? 1,
    opacity: kf.opacity ?? 1,
  };
}

function lerp(start: number, end: number, t: number): number {
  return start + (end - start) * t;
}

/**
 * Sample a `LayerAnimationTrack` at normalized progress `progress` in `[0.0, 1.0]`.
 * Supports arbitrary multi-keyframe choreography and holds terminal states cleanly.
 */
export function sampleTrackAtProgress(
  track: LayerAnimationTrack | undefined,
  progress: number,
): InterpolatedTransform {
  if (!track || track.keyframes.length === 0) {
    return IDENTITY_TRANSFORM;
  }

  const keyframes = track.keyframes;
  const p = clamp01(progress);

  const first = keyframes[0];
  if (keyframes.length === 1 || p <= first.at) {
    return keyframeToTransform(first);
  }

  const last = keyframes[keyframes.length - 1];
  if (p >= last.at) {
    return keyframeToTransform(last);
  }

  for (let i = 0; i < keyframes.length - 1; i += 1) {
    const kfA = keyframes[i];
    const kfB = keyframes[i + 1];
    if (p >= kfA.at && p <= kfB.at) {
      const span = kfB.at - kfA.at;
      if (span <= 1e-6) {
        return keyframeToTransform(kfB);
      }
      const localT = applyTrackEasing((p - kfA.at) / span, track.ease);
      const a = keyframeToTransform(kfA);
      const b = keyframeToTransform(kfB);
      return {
        x: lerp(a.x, b.x, localT),
        y: lerp(a.y, b.y, localT),
        rotate: lerp(a.rotate, b.rotate, localT),
        scale: lerp(a.scale, b.scale, localT),
        opacity: lerp(a.opacity, b.opacity, localT),
      };
    }
  }

  return keyframeToTransform(last);
}
