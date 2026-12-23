import { useRef, useState, type PointerEvent } from "react";
import { type MotionValue, motion, useMotionValueEvent } from "framer-motion";
import {
  ArrowRight,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  SkipBack,
  SkipForward,
} from "lucide-react";
import type { PlaybackSpeed, StepInteractionPhase } from "../../types/timeline";
import { clamp01 } from "../../utils/timelineInterpolator";

export interface TransportBarProps {
  phase: StepInteractionPhase;
  speed: PlaybackSpeed;
  progressMv: MotionValue<number>;
  durationSec: number;
  durationLabel: string;
  canPrev: boolean;
  canNext: boolean;
  isLastStep: boolean;
  onPrimaryAction: () => void;
  onPrevStep: () => void;
  onNextStep: () => void;
  onReplay: () => void;
  onSeek: (normalizedProgress: number) => void;
  onChangeSpeed: (speed: PlaybackSpeed) => void;
}

const SPEEDS: PlaybackSpeed[] = [0.75, 1, 1.5];

function ElapsedTimeReadout({
  progressMv,
  durationSec,
}: {
  progressMv: MotionValue<number>;
  durationSec: number;
}) {
  const [tenths, setTenths] = useState<number>(() =>
    Math.round(progressMv.get() * durationSec * 10),
  );

  useMotionValueEvent(progressMv, "change", (latest) => {
    const nextTenths = Math.round(clamp01(latest) * durationSec * 10);
    setTenths((prev) => (prev === nextTenths ? prev : nextTenths));
  });

  const elapsedFormatted = (tenths / 10).toFixed(1).padStart(4, "0");
  const totalFormatted = durationSec.toFixed(1).padStart(4, "0");

  return (
    <span className="font-serif-cn font-black text-xs text-ink tabular-nums">
      {elapsedFormatted}s <span className="text-ink-soft font-normal">/ {totalFormatted}s</span>
    </span>
  );
}

export function TransportBar({
  phase,
  speed,
  progressMv,
  durationSec,
  durationLabel,
  canPrev,
  canNext,
  isLastStep,
  onPrimaryAction,
  onPrevStep,
  onNextStep,
  onReplay,
  onSeek,
  onChangeSpeed,
}: TransportBarProps) {
  const railRef = useRef<HTMLDivElement | null>(null);
  const isGenerating = phase === "generating";

  const handleRailPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    if (isGenerating || !railRef.current) return;
    const rect = railRef.current.getBoundingClientRect();
    if (rect.width <= 0) return;
    const ratio = clamp01((event.clientX - rect.left) / rect.width);
    onSeek(ratio);
  };

  let primaryLabel = "触发动作";
  let PrimaryIcon = Play;
  if (phase === "generating") {
    primaryLabel = "等待就绪";
    PrimaryIcon = Loader2;
  } else if (phase === "playing") {
    primaryLabel = "暂停";
    PrimaryIcon = Pause;
  } else if (phase === "paused") {
    primaryLabel = "继续播放";
    PrimaryIcon = Play;
  } else if (phase === "completed") {
    primaryLabel = isLastStep ? "重播本步" : "下一步";
    PrimaryIcon = isLastStep ? RotateCcw : ArrowRight;
  }

  return (
    <div className="mt-4 rounded-card border border-ink-line bg-paper-deep/65 px-4 py-3.5 space-y-3">
      {/* 6px Chili-Gold Scrubbable Progress Rail */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-xs">
          <ElapsedTimeReadout progressMv={progressMv} durationSec={durationSec} />
          <span className="text-xs text-ink-soft">
            灶台实操参考：<strong className="font-medium text-ink">{durationLabel}</strong>
          </span>
        </div>

        <div
          ref={railRef}
          role="progressbar"
          aria-label="当前步骤动画播放进度（点击可跳帧预览）"
          aria-valuemin={0}
          aria-valuemax={100}
          onPointerDown={handleRailPointerDown}
          className={`group relative h-2.5 flex items-center ${
            isGenerating ? "cursor-not-allowed opacity-50" : "cursor-pointer"
          }`}
        >
          <div className="w-full h-1.5 rounded-full bg-ink/15 overflow-hidden">
            <motion.div
              className="h-full w-full bg-chili-gold rounded-full"
              style={{
                scaleX: progressMv,
                transformOrigin: "left",
              }}
            />
          </div>
        </div>
      </div>

      {/* Primary Action, Step Transport & Speed Segmented Control */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={isGenerating}
            onClick={onPrimaryAction}
            aria-label={primaryLabel}
            className="h-[46px] px-5 rounded-btn bg-vermilion hover:bg-vermilion-deep hover:-translate-y-[1px] active:translate-y-0 text-cream text-sm font-medium inline-flex items-center gap-2 transition-all focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-chili-gold disabled:opacity-50 disabled:pointer-events-none"
          >
            <PrimaryIcon
              className={`w-4 h-4 shrink-0 ${isGenerating ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            <span>{primaryLabel}</span>
          </button>

          <button
            type="button"
            disabled={!canPrev}
            onClick={onPrevStep}
            aria-label="上一步 (左方向键)"
            title="上一步 (←)"
            className="w-11 h-11 rounded-full border border-ink-line bg-paper text-ink hover:bg-paper-deep inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold disabled:opacity-40 disabled:pointer-events-none"
          >
            <SkipBack className="w-4 h-4" aria-hidden="true" />
          </button>

          <button
            type="button"
            disabled={!canNext}
            onClick={onNextStep}
            aria-label="下一步 (右方向键)"
            title="下一步 (→)"
            className="w-11 h-11 rounded-full border border-ink-line bg-paper text-ink hover:bg-paper-deep inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold disabled:opacity-40 disabled:pointer-events-none"
          >
            <SkipForward className="w-4 h-4" aria-hidden="true" />
          </button>

          <button
            type="button"
            disabled={isGenerating}
            onClick={onReplay}
            aria-label="重播当前步骤"
            title="重播本步"
            className="w-11 h-11 rounded-full border border-ink-line bg-paper text-ink hover:bg-paper-deep inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold disabled:opacity-40 disabled:pointer-events-none"
          >
            <RotateCcw className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>

        <div
          role="group"
          aria-label="动画播放倍速切换"
          className="inline-flex rounded-btn border border-ink-line overflow-hidden bg-paper"
        >
          {SPEEDS.map((option) => {
            const active = speed === option;
            return (
              <button
                key={option}
                type="button"
                aria-pressed={active}
                aria-label={`${option} 倍速`}
                onClick={() => onChangeSpeed(option)}
                className={`h-10 px-3 text-xs tabular-nums transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-chili-gold ${
                  active
                    ? "bg-vermilion text-cream font-medium"
                    : "bg-paper text-ink-soft hover:bg-paper-deep"
                }`}
              >
                {option}×
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
