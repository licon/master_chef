import { Clock, Flame } from "lucide-react";
import type { HeatLevel, RecipeOutline, RecipeStepSpec } from "../../types/recipe";

export interface ChefInstructionCardProps {
  outline?: RecipeOutline;
  step?: RecipeStepSpec;
}

const HEAT_TEXT: Record<HeatLevel, string> = {
  none: "案板备料 · 无火",
  low: "小火微温",
  medium: "中火稳煸",
  high: "猛火急攻",
};

export function ChefInstructionCard({ outline, step }: ChefInstructionCardProps) {
  if (!step) {
    return (
      <div className="rounded-stage border border-ink-line bg-paper p-6 lg:p-7 flex flex-col justify-center min-h-[300px] space-y-3">
        <span className="inline-flex self-start px-2.5 py-0.5 rounded-full border border-ink-line text-xs text-ink-soft">
          主厨灶台手账
        </span>
        <h2 className="font-serif-cn text-2xl lg:text-3xl font-bold text-ink">
          等待开火掌勺
        </h2>
        <p className="text-[15px] text-ink-soft leading-[1.7]">
          在左侧输入任意想学的菜肴，主厨 Agent 将为你拆解工序、绘制分层矢量食材，并生成可逐帧操控的交互式灶台手账。
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Recipe Title Header Banner */}
      {outline ? (
        <header className="space-y-1.5 px-1">
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-soft">
            <span className="px-2.5 py-0.5 rounded-full bg-paper-deep border border-ink-line font-medium text-ink">
              {outline.cuisineTag}
            </span>
            <span className="inline-flex items-center gap-1 tabular-nums">
              <Clock className="w-3.5 h-3.5" aria-hidden="true" />
              {outline.totalTimeLabel}
            </span>
          </div>
          <h1 className="font-serif-cn font-black text-3xl lg:text-[38px] leading-[1.12] tracking-tight text-ink">
            {outline.title}
          </h1>
          {outline.subtitle ? (
            <p className="text-xs sm:text-sm text-ink-soft">{outline.subtitle}</p>
          ) : null}
        </header>
      ) : null}

      {/* Chef Step Instruction Card */}
      <article
        aria-label={`第 ${step.stepIndex} 步师傅口令：${step.title}`}
        className="rounded-stage border border-ink-line bg-paper p-6 space-y-5"
      >
        <div className="flex items-start gap-3.5">
          <div
            aria-hidden="true"
            className="w-11 h-11 shrink-0 rounded-xl bg-vermilion text-cream flex items-center justify-center font-serif-cn font-black text-xl tracking-tight"
          >
            {step.actionBadge}
          </div>
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="font-serif-cn font-black text-vermilion tabular-nums tracking-wider">
                第 {String(step.stepIndex).padStart(2, "0")} 步
              </span>
              <span className="text-ink-line">·</span>
              <span className="inline-flex items-center gap-1 text-ink-soft">
                <Flame className="w-3 h-3 text-vermilion" aria-hidden="true" />
                {HEAT_TEXT[step.heatLevel]}
              </span>
              <span className="text-ink-line">·</span>
              <span className="text-ink-soft tabular-nums">{step.durationLabel}</span>
            </div>
            <h2 className="font-serif-cn font-bold text-[26px] lg:text-[32px] leading-[1.15] text-ink">
              {step.title}
            </h2>
          </div>
        </div>

        <p className="text-[15px] leading-[1.7] text-ink">{step.summary}</p>

        {step.keyPoints.length > 0 ? (
          <div className="space-y-2 pt-1">
            <h3 className="text-xs font-semibold tracking-wider text-ink-soft">
              掌勺关键要点
            </h3>
            <ul className="space-y-1.5 text-[14px] leading-[1.6] text-ink-soft">
              {step.keyPoints.map((point) => (
                <li key={point} className="flex items-start gap-2.5">
                  <span
                    className="mt-2 w-1.5 h-1.5 rounded-full bg-vermilion shrink-0"
                    aria-hidden="true"
                  />
                  <span>{point}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {step.chefTip ? (
          <blockquote className="border-l-[3px] border-vermilion bg-paper-deep/65 px-4 py-3 rounded-r-xl text-[14px] leading-[1.6] text-ink">
            <strong className="font-semibold text-vermilion">师傅叮嘱：</strong>
            <span>{step.chefTip}</span>
          </blockquote>
        ) : null}
      </article>
    </div>
  );
}
