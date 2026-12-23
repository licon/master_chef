import type { RecipeStepSpec } from "../../types/recipe";

export interface StepRailProps {
  steps: RecipeStepSpec[];
  currentStepIndex: number;
  readyStepIndices: Set<number>;
  onSelectStep: (stepIndex: number) => void;
}

export function StepRail({
  steps,
  currentStepIndex,
  readyStepIndices,
  onSelectStep,
}: StepRailProps) {
  if (steps.length === 0) return null;

  return (
    <div
      role="tablist"
      aria-label="烹饪步骤轨道"
      className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5"
    >
      {steps.map((step) => {
        const isActive = step.stepIndex === currentStepIndex;
        const isReady = readyStepIndices.has(step.stepIndex);
        return (
          <button
            key={step.stepIndex}
            role="tab"
            type="button"
            aria-selected={isActive}
            onClick={() => onSelectStep(step.stepIndex)}
            className={`text-left rounded-card border p-3 transition-colors ${
              isActive
                ? "border-vermilion bg-paper-deep"
                : "border-ink-line bg-paper hover:bg-paper-deep/70"
            }`}
          >
            <div className="flex items-center justify-between text-xs">
              <span className="font-serif-cn font-black tabular-nums text-vermilion">
                {String(step.stepIndex).padStart(2, "0")}
              </span>
              <span className="text-[11px] text-ink-soft">
                {isReady ? step.actionBadge : "绘图中"}
              </span>
            </div>
            <div className="mt-1 text-xs font-medium text-ink truncate">{step.title}</div>
          </button>
        );
      })}
    </div>
  );
}
