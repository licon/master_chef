import { useRef, type KeyboardEvent } from "react";
import { type MotionValue, motion } from "framer-motion";
import { Check, Loader2 } from "lucide-react";
import type { RecipeStepSpec } from "../../types/recipe";

export interface StepRailProps {
  steps: RecipeStepSpec[];
  currentStepIndex: number;
  readyStepIndices: Set<number>;
  completedStepIndices: Record<number, boolean>;
  progressMv: MotionValue<number>;
  onSelectStep: (stepIndex: number) => void;
}

export function StepRail({
  steps,
  currentStepIndex,
  readyStepIndices,
  completedStepIndices,
  progressMv,
  onSelectStep,
}: StepRailProps) {
  const tabRefs = useRef<Record<number, HTMLButtonElement | null>>({});

  if (steps.length === 0) return null;

  const handleTabKeyDown = (event: KeyboardEvent<HTMLButtonElement>, idx: number) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    const delta = event.key === "ArrowRight" ? 1 : -1;
    const nextPos = (idx + delta + steps.length) % steps.length;
    const targetStep = steps[nextPos];
    if (targetStep) {
      onSelectStep(targetStep.stepIndex);
      tabRefs.current[targetStep.stepIndex]?.focus();
    }
  };

  return (
    <section aria-label="烹饪步骤进度轨道" className="space-y-2">
      <div className="flex items-center justify-between px-0.5">
        <span className="text-xs font-semibold tracking-wider text-ink-soft">
          烹饪工序轨道（共 {steps.length} 步 · 可直接点选或按 ←/→ 切换）
        </span>
        <span className="text-xs text-ink-soft tabular-nums">
          已就绪 {readyStepIndices.size} / {steps.length}
        </span>
      </div>

      <div
        role="tablist"
        aria-label="烹饪步骤轨道"
        className="flex md:grid md:grid-cols-4 xl:grid-cols-7 gap-2.5 overflow-x-auto pb-1 snap-x snap-mandatory"
      >
        {steps.map((step, arrayIdx) => {
          const isActive = step.stepIndex === currentStepIndex;
          const isReady = readyStepIndices.has(step.stepIndex);
          const isCompleted = Boolean(completedStepIndices[step.stepIndex]);

          return (
            <button
              key={step.stepIndex}
              ref={(el) => {
                tabRefs.current[step.stepIndex] = el;
              }}
              role="tab"
              type="button"
              aria-selected={isActive}
              aria-label={`第 ${step.stepIndex} 步 ${step.title} (${
                isCompleted ? "已完成" : isReady ? "已就绪" : "绘图中"
              })`}
              onClick={() => onSelectStep(step.stepIndex)}
              onKeyDown={(e) => handleTabKeyDown(e, arrayIdx)}
              className={`relative overflow-hidden snap-start shrink-0 min-w-[138px] md:min-w-0 min-h-[72px] text-left rounded-card border p-3 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold ${
                isActive
                  ? "border-vermilion bg-paper-deep shadow-sm"
                  : isReady
                    ? "border-ink-line bg-paper hover:bg-paper-deep/80"
                    : "border-dashed border-ink-line bg-paper/65 hover:bg-paper-deep/40"
              }`}
            >
              <div className="flex items-center justify-between text-xs gap-1">
                <span
                  className={`font-serif-cn font-black tabular-nums ${
                    isActive || isCompleted ? "text-vermilion" : "text-ink-soft"
                  }`}
                >
                  {String(step.stepIndex).padStart(2, "0")}
                </span>

                {isCompleted ? (
                  <span
                    className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full bg-vermilion/12 text-vermilion text-[11px] font-medium"
                    title="本步已体验完成"
                  >
                    <Check className="w-3 h-3 stroke-[2.5]" aria-hidden="true" />
                    <span>{step.actionBadge}</span>
                  </span>
                ) : isReady ? (
                  <span
                    className={`px-1.5 py-0.5 rounded text-[11px] font-serif-cn font-bold ${
                      isActive
                        ? "bg-vermilion text-cream"
                        : "bg-paper-deep text-ink-soft"
                    }`}
                  >
                    {step.actionBadge}
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-[11px] text-ink-soft">
                    <Loader2 className="w-3 h-3 animate-spin text-chili-gold" aria-hidden="true" />
                    <span>绘图中</span>
                  </span>
                )}
              </div>

              <div
                className={`mt-1.5 text-xs font-medium truncate ${
                  isReady ? "text-ink" : "text-ink-soft"
                }`}
              >
                {step.title}
              </div>

              {/* Active step bottom chili-gold real-time progress bar */}
              {isActive ? (
                <div className="absolute bottom-0 inset-x-0 h-[3px] bg-ink/10">
                  <motion.div
                    className="h-full w-full bg-chili-gold"
                    style={{
                      scaleX: progressMv,
                      transformOrigin: "left",
                    }}
                  />
                </div>
              ) : null}
            </button>
          );
        })}
      </div>
    </section>
  );
}
