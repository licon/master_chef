import type { RecipeStepSpec } from "../../types/recipe";

export interface ChefInstructionCardProps {
  step?: RecipeStepSpec;
}

export function ChefInstructionCard({ step }: ChefInstructionCardProps) {
  if (!step) {
    return (
      <div className="rounded-stage border border-ink-line bg-paper p-6 flex flex-col justify-center min-h-[280px]">
        <p className="font-serif-cn text-2xl font-bold text-ink">等待开火掌勺</p>
        <p className="mt-2 text-sm text-ink-soft leading-relaxed">
          在左侧输入任意想学的菜肴，主厨 Agent 将为你拆解工序、绘制矢量食材并生成可点击操控的灶台手账。
        </p>
      </div>
    );
  }

  return (
    <article className="rounded-stage border border-ink-line bg-paper p-6 space-y-5">
      <div className="flex items-start gap-3.5">
        <div className="w-11 h-11 shrink-0 rounded-xl bg-vermilion text-cream flex items-center justify-center font-serif-cn font-black text-lg">
          {step.actionBadge}
        </div>
        <div>
          <span className="text-xs font-serif-cn font-black text-vermilion tabular-nums">
            第 {String(step.stepIndex).padStart(2, "0")} 步
          </span>
          <h2 className="font-serif-cn font-bold text-2xl lg:text-[32px] leading-tight text-ink">
            {step.title}
          </h2>
        </div>
      </div>

      <p className="text-[15px] leading-[1.7] text-ink">{step.summary}</p>

      {step.keyPoints.length > 0 ? (
        <ul className="space-y-1.5 text-sm text-ink-soft list-disc pl-5">
          {step.keyPoints.map((point) => (
            <li key={point}>{point}</li>
          ))}
        </ul>
      ) : null}

      {step.chefTip ? (
        <blockquote className="border-l-[3px] border-vermilion bg-paper-deep/65 px-4 py-3 rounded-r-xl text-sm text-ink">
          <strong className="font-semibold">师傅叮嘱：</strong>
          {step.chefTip}
        </blockquote>
      ) : null}
    </article>
  );
}
