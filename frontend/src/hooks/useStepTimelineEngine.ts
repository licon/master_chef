import { useCallback, useEffect, useRef } from "react";
import { type MotionValue, useAnimationFrame, useMotionValue } from "framer-motion";
import type { PlaybackSpeed, StepInteractionPhase } from "../types/timeline";
import { clamp01 } from "../utils/timelineInterpolator";

export interface UseStepTimelineEngineOptions {
  /** Unique step identity `${recipeId}:${stepIndex}:${assetVersion}` */
  stepKey: string;
  phase: StepInteractionPhase;
  durationSec: number;
  playbackSpeed: PlaybackSpeed;
  reducedMotion: boolean;
  onComplete: () => void;
}

export interface StepTimelineEngine {
  progressMv: MotionValue<number>;
  seek: (normalizedProgress: number) => void;
  restart: () => void;
}

/**
 * 60fps Framer Motion `MotionValue` clock driving normalized `progress` in `[0, 1]`.
 * Enables zero-React-rerender SVG layer interpolation with instant pause, resume, seek, and speed changes.
 */
export function useStepTimelineEngine({
  stepKey,
  phase,
  durationSec,
  playbackSpeed,
  reducedMotion,
  onComplete,
}: UseStepTimelineEngineOptions): StepTimelineEngine {
  const progressMv = useMotionValue(0);
  const prevPhaseRef = useRef<StepInteractionPhase>(phase);
  const prevStepKeyRef = useRef<string>(stepKey);
  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;

  useEffect(() => {
    if (prevStepKeyRef.current !== stepKey) {
      prevStepKeyRef.current = stepKey;
      progressMv.set(0);
    }
  }, [stepKey, progressMv]);

  useEffect(() => {
    const prevPhase = prevPhaseRef.current;
    prevPhaseRef.current = phase;

    if (phase === "generating" || phase === "awaiting_action") {
      progressMv.set(0);
      return;
    }

    if (phase === "playing" && (prevPhase === "completed" || progressMv.get() >= 0.999)) {
      progressMv.set(0);
      return;
    }

    if (phase === "completed") {
      progressMv.set(1);
    }
  }, [phase, progressMv]);

  useAnimationFrame((_time, deltaMs) => {
    if (phase !== "playing") return;

    // Cap single frame delta to 100ms so backgrounded tabs never cause sudden jumps
    const deltaSec = Math.min(Math.max(deltaMs, 0), 100) / 1000;
    const baseDuration = reducedMotion
      ? Math.min(durationSec, 1.2)
      : Math.max(durationSec, 0.5);

    const next = progressMv.get() + (deltaSec * playbackSpeed) / baseDuration;
    if (next >= 1) {
      progressMv.set(1);
      onCompleteRef.current();
    } else {
      progressMv.set(next);
    }
  });

  const seek = useCallback(
    (normalizedProgress: number) => {
      progressMv.set(clamp01(normalizedProgress));
    },
    [progressMv],
  );

  const restart = useCallback(() => {
    progressMv.set(0);
  }, [progressMv]);

  return { progressMv, seek, restart };
}
