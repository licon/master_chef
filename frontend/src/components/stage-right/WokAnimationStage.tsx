import type { HeatLevel } from "../../types/recipe";
import type { StepInteractionPhase, StepTimeline } from "../../types/timeline";

export interface WokAnimationStageProps {
  stepIndex: number;
  totalSteps: number;
  heatLevel: HeatLevel;
  svgUrl?: string;
  timeline?: StepTimeline;
  phase: StepInteractionPhase;
  onTriggerHotspot: () => void;
}

const HEAT_LABEL_MAP: Record<HeatLevel, string> = {
  none: "无火 · 备料",
  low: "小火",
  medium: "中火",
  high: "猛火",
};

export function WokAnimationStage({
  stepIndex,
  totalSteps,
  heatLevel,
  timeline,
  phase,
  onTriggerHotspot,
}: WokAnimationStageProps) {
  return (
    <div className="relative aspect-[640/460] w-full rounded-stage bg-ink text-cream shadow-stage overflow-hidden select-none">
      <div className="absolute top-4 left-5 z-10 px-3 py-1 rounded-full bg-stage-surface text-xs font-serif-cn font-black tracking-wider tabular-nums">
        STEP {String(stepIndex).padStart(2, "0")} / {String(totalSteps).padStart(2, "0")}
      </div>
      <div className="absolute top-4 right-5 z-10 px-3 py-1 rounded-full bg-stage-surface text-xs text-chili-gold font-medium">
        {HEAT_LABEL_MAP[heatLevel]}
      </div>

      {/* SVG 640x460 Stage Viewport Skeleton */}
      <svg
        viewBox="0 0 640 460"
        className="w-full h-full"
        role="img"
        aria-label="交互式灶台烹饪动画舞台"
      >
        <defs>
          <radialGradient id="wokGlow" cx="50%" cy="62%" r="45%">
            <stop offset="0%" stopColor="#3B2316" stopOpacity="0.8" />
            <stop offset="100%" stopColor="#1B1412" stopOpacity="0" />
          </radialGradient>
        </defs>
        <rect width="640" height="460" fill="#1B1412" />
        <rect width="640" height="460" fill="url(#wokGlow)" />
        <ellipse cx="320" cy="275" rx="165" ry="118" fill="#2A1D17" stroke="#5A473D" strokeWidth="4" />

        {timeline && phase === "awaiting_action" ? (
          <g
            role="button"
            tabIndex={0}
            aria-label={timeline.hotspot.label}
            onClick={onTriggerHotspot}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onTriggerHotspot();
              }
            }}
            className="cursor-pointer"
          >
            <circle
              cx={timeline.hotspot.anchor.x}
              cy={timeline.hotspot.anchor.y}
              r={timeline.hotspot.anchor.radius}
              fill="rgba(226, 163, 38, 0.16)"
              stroke={timeline.hotspot.highlightColor}
              strokeWidth="2.5"
            />
          </g>
        ) : null}
      </svg>

      <div className="absolute bottom-4 inset-x-0 flex justify-center pointer-events-none">
        <button
          type="button"
          onClick={onTriggerHotspot}
          className="pointer-events-auto px-4 py-2 rounded-full bg-stage-surface/95 border border-chili-gold/60 text-xs text-cream hover:border-chili-gold transition-colors"
        >
          {timeline?.hotspot.label ?? "等待菜谱生成或点击热区触发本步烹饪动作"}
        </button>
      </div>
    </div>
  );
}
