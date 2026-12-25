import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  CheckCircle2,
  ChevronDown,
  Circle,
  Clock,
  Coins,
  Loader2,
  Palette,
  RefreshCw,
} from "lucide-react";
import {
  formatExactTokenNumber,
  formatMetricsTooltip,
  formatTaskElapsedMs,
  formatTokenCount,
  getStreamErrorTitle,
  type StreamErrorPhase,
} from "../../store/studioStore";
import type {
  GlobalNodeId,
  GlobalNodeStatus,
  GlobalNodeTrace,
  StepSandboxTrace,
  StepTraceStatus,
} from "../../types/agent-events";
import type {
  GenerationMetrics,
  RecipeBuildStatus,
  RecipeStepSpec,
  VisualSpec,
} from "../../types/recipe";

export interface AgentTraceStreamProps {
  nodeTraces: Record<GlobalNodeId, GlobalNodeTrace>;
  stepTraces: StepSandboxTrace[];
  steps?: RecipeStepSpec[];
  visualSpec?: VisualSpec | null;
  metrics?: GenerationMetrics | null;
  generationStartedAtMs?: number | null;
  generationBaseElapsedMs?: number;
  currentStepIndex: number;
  recipeStatus?: RecipeBuildStatus;
  isPreset?: boolean;
  isOwner?: boolean;
  isGenerating: boolean;
  isResuming: boolean;
  streamError: string | null;
  streamErrorPhase?: StreamErrorPhase | null;
  onSelectStep: (stepIndex: number) => void;
  onResumeRecipe: () => void;
}

function NodeStatusIcon({ status }: { status: GlobalNodeStatus }) {
  if (status === "completed") {
    return <CheckCircle2 className="w-4 h-4 text-jade shrink-0" aria-hidden="true" />;
  }
  if (status === "running") {
    return <Loader2 className="w-4 h-4 text-chili-gold animate-spin shrink-0" aria-hidden="true" />;
  }
  if (status === "failed") {
    return <AlertTriangle className="w-4 h-4 text-vermilion shrink-0" aria-hidden="true" />;
  }
  return <Circle className="w-4 h-4 text-ink-line shrink-0" aria-hidden="true" />;
}

function formatDurationMs(ms?: number): string | null {
  if (ms === undefined || ms <= 0) return null;
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(1)}s`;
  }
  return `${ms}ms`;
}

function getStepStatusBadge(trace: StepSandboxTrace): {
  label: string;
  className: string;
  spinning?: boolean;
} {
  const status: StepTraceStatus = trace.status;
  switch (status) {
    case "ready":
      return {
        label: "已就绪",
        className: "bg-jade/15 text-jade border-jade/35",
      };
    case "fallback_ready":
      return {
        label: "已就绪",
        className: "bg-jade/15 text-jade border-jade/35",
      };
    case "retrying":
      return {
        label: "精修优化中",
        className: "bg-chili-gold/20 text-ink border-chili-gold/60",
        spinning: true,
      };
    case "running_sandbox":
      return {
        label: "画面渲染中",
        className: "bg-chili-gold/15 text-ink border-chili-gold/40",
        spinning: true,
      };
    case "coding":
      return {
        label: "绘制插画",
        className: "bg-paper-deep text-ink-soft border-ink-line",
        spinning: true,
      };
    case "planning":
      return {
        label: "构思分镜",
        className: "bg-paper-deep text-ink-soft border-ink-line",
        spinning: true,
      };
    case "failed":
      return {
        label: "生成未完成",
        className: "bg-vermilion/12 text-vermilion border-vermilion/35",
      };
    default:
      return {
        label: "排队准备",
        className: "bg-paper text-ink-soft/80 border-ink-line",
      };
  }
}

export function AgentTraceStream({
  nodeTraces,
  stepTraces,
  steps = [],
  visualSpec,
  metrics,
  generationStartedAtMs = null,
  generationBaseElapsedMs = 0,
  currentStepIndex,
  recipeStatus,
  isPreset = false,
  isOwner = true,
  isGenerating,
  isResuming,
  streamError,
  streamErrorPhase,
  onSelectStep,
  onResumeRecipe,
}: AgentTraceStreamProps) {
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [isMetricsOpen, setIsMetricsOpen] = useState<boolean>(false);

  useEffect(() => {
    if (!isGenerating || generationStartedAtMs === null) {
      return;
    }
    setNowMs(Date.now());
    const timerId = window.setInterval(() => {
      setNowMs(Date.now());
    }, 200);
    return () => window.clearInterval(timerId);
  }, [isGenerating, generationStartedAtMs]);

  const liveElapsedMs =
    isGenerating && generationStartedAtMs !== null
      ? Math.max(
          metrics?.elapsedMs ?? 0,
          generationBaseElapsedMs + Math.max(0, nowMs - generationStartedAtMs),
        )
      : (metrics?.elapsedMs ?? 0);

  const hasTaskMetrics =
    !isPreset &&
    (isGenerating ||
      Boolean(
        metrics &&
          (metrics.elapsedMs > 0 || metrics.totalTokens > 0 || metrics.llmCalls > 0),
      ));

  const sortedTraces = [...stepTraces].sort((a, b) => a.stepIndex - b.stepIndex);
  const stepMetaByIndex = new Map<number, RecipeStepSpec>();
  for (const s of steps) {
    stepMetaByIndex.set(s.stepIndex, s);
  }

  const readyStepsCount = sortedTraces.filter(
    (t) => t.status === "ready" || t.status === "fallback_ready",
  ).length;
  const totalStepsCount = Math.max(steps.length, sortedTraces.length);

  const stepGenNodeStatus: GlobalNodeStatus =
    totalStepsCount === 0
      ? "idle"
      : isGenerating && readyStepsCount < totalStepsCount
        ? "running"
        : readyStepsCount > 0
          ? "completed"
          : recipeStatus === "failed"
            ? "failed"
            : "idle";

  const hasIncompleteSteps = totalStepsCount > 0 && readyStepsCount < totalStepsCount;
  const canShowResumeButton =
    !isGenerating &&
    !isPreset &&
    isOwner &&
    (recipeStatus === "failed" ||
      (recipeStatus === "generating" && (totalStepsCount === 0 || hasIncompleteSteps)) ||
      hasIncompleteSteps);

  const paletteEntries = Object.entries(visualSpec?.colorPalette ?? {}).slice(0, 10);

  const inputTokens = metrics?.inputTokens ?? 0;
  const outputTokens = metrics?.outputTokens ?? 0;
  const totalTokens = metrics?.totalTokens ?? inputTokens + outputTokens;
  const llmCalls = metrics?.llmCalls ?? 0;
  const isEstimated = Boolean(metrics?.isEstimated);
  const tokenSplitTotal = Math.max(1, inputTokens + outputTokens);
  const inputRatioPct =
    inputTokens + outputTokens > 0
      ? Math.round((inputTokens / tokenSplitTotal) * 100)
      : 0;
  const outputRatioPct =
    inputTokens + outputTokens > 0 ? Math.max(0, 100 - inputRatioPct) : 0;

  return (
    <section
      className="flex-1 min-h-0 overflow-y-auto p-4 space-y-3"
      aria-label="菜谱动画制作进度"
    >
      <div className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold tracking-wider text-ink-soft shrink-0">
            菜谱动画制作进度
          </h2>
          {isPreset ? (
            <span className="px-2 py-0.5 rounded-full bg-vermilion/12 text-vermilion text-[11px] font-medium shrink-0">
              精选示例
            </span>
          ) : hasTaskMetrics ? (
            <div
              className="flex items-center gap-1.5 min-w-0 shrink-0"
              aria-label="任务耗时与 Token 统计"
            >
              <span
                title={`任务累计耗时 ${formatTaskElapsedMs(liveElapsedMs)}`}
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[11px] font-medium tabular-nums ${
                  isGenerating
                    ? "border-chili-gold/55 bg-chili-gold/15 text-ink"
                    : "border-ink-line bg-paper text-ink-soft"
                }`}
              >
                <Clock
                  className={`w-3 h-3 shrink-0 ${isGenerating ? "text-vermilion" : "text-ink-soft"}`}
                  aria-hidden="true"
                />
                <span>{formatTaskElapsedMs(liveElapsedMs)}</span>
              </span>

              <button
                type="button"
                onClick={() => setIsMetricsOpen((prev) => !prev)}
                aria-expanded={isMetricsOpen}
                aria-label="展开或收起输入与输出 Token 明细"
                title={`${formatMetricsTooltip(liveElapsedMs, metrics)}（点击展开输入/输出明细）`}
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[11px] font-medium tabular-nums transition-colors ${
                  isMetricsOpen
                    ? "border-vermilion bg-paper-deep text-ink"
                    : "border-ink-line bg-paper hover:bg-paper-deep text-ink-soft hover:text-ink"
                }`}
              >
                <Coins className="w-3 h-3 text-chili-gold shrink-0" aria-hidden="true" />
                <span>
                  {formatTokenCount(
                    totalTokens,
                    isEstimated,
                    isGenerating && llmCalls === 0,
                  )}
                </span>
                <ChevronDown
                  className={`w-3 h-3 shrink-0 transition-transform ${
                    isMetricsOpen ? "rotate-180 text-vermilion" : "text-ink-soft/80"
                  }`}
                  aria-hidden="true"
                />
              </button>
            </div>
          ) : null}
        </div>

        {hasTaskMetrics && isMetricsOpen ? (
          <div
            role="region"
            aria-label="Token 消耗分项明细"
            className="rounded-xl border border-ink-line bg-paper p-2.5 text-[11px] space-y-2"
          >
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg border border-ink-line/70 bg-studio-bg px-2.5 py-1.5 space-y-0.5">
                <div className="flex items-center justify-between text-ink-soft">
                  <span className="inline-flex items-center gap-1">
                    <ArrowUpRight className="w-3 h-3 text-ink-soft shrink-0" aria-hidden="true" />
                    <span>输入 Tokens</span>
                  </span>
                  {inputTokens + outputTokens > 0 ? (
                    <span className="text-[10px] tabular-nums">{inputRatioPct}%</span>
                  ) : null}
                </div>
                <div className="font-semibold text-xs text-ink tabular-nums">
                  {isGenerating && llmCalls === 0
                    ? "--"
                    : formatExactTokenNumber(inputTokens, isEstimated)}
                </div>
              </div>

              <div className="rounded-lg border border-ink-line/70 bg-studio-bg px-2.5 py-1.5 space-y-0.5">
                <div className="flex items-center justify-between text-ink-soft">
                  <span className="inline-flex items-center gap-1">
                    <ArrowDownLeft className="w-3 h-3 text-vermilion shrink-0" aria-hidden="true" />
                    <span>输出 Tokens</span>
                  </span>
                  {inputTokens + outputTokens > 0 ? (
                    <span className="text-[10px] tabular-nums">{outputRatioPct}%</span>
                  ) : null}
                </div>
                <div className="font-semibold text-xs text-vermilion tabular-nums">
                  {isGenerating && llmCalls === 0
                    ? "--"
                    : formatExactTokenNumber(outputTokens, isEstimated)}
                </div>
              </div>
            </div>

            {inputTokens + outputTokens > 0 ? (
              <div
                className="h-1.5 w-full rounded-full bg-paper-deep overflow-hidden flex"
                aria-hidden="true"
              >
                <div
                  className="h-full bg-ink-soft/65 transition-all duration-300"
                  style={{ width: `${inputRatioPct}%` }}
                />
                <div
                  className="h-full bg-vermilion transition-all duration-300"
                  style={{ width: `${outputRatioPct}%` }}
                />
              </div>
            ) : null}

            <div className="flex items-center justify-between text-[10px] text-ink-soft tabular-nums pt-0.5">
              <span>
                合计（输入 + 输出）：
                <strong className="text-ink font-semibold">
                  {isGenerating && llmCalls === 0
                    ? "--"
                    : `${formatExactTokenNumber(totalTokens, isEstimated)} tokens`}
                </strong>
              </span>
              <span>
                {llmCalls} 次调用{isEstimated ? " · 含估算" : ""}
              </span>
            </div>
          </div>
        ) : null}
      </div>

      {/* Stream Error Diagnostic Banner */}
      {streamError ? (
        <div
          role="alert"
          className="rounded-card border border-vermilion/50 bg-vermilion/10 p-3 text-xs text-ink space-y-1.5"
        >
          <div className="flex items-center gap-1.5 font-semibold text-vermilion">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
            <span>{getStreamErrorTitle(streamErrorPhase)}</span>
          </div>
          <p className="text-ink-soft leading-relaxed break-words">{streamError}</p>
        </div>
      ) : null}

      {/* Breakpoint Resume / Retry Action Card (only shown when steps are actually missing or generation interrupted) */}
      {canShowResumeButton ? (
        <div className="rounded-card border border-chili-gold/65 bg-chili-gold/12 p-3 text-xs space-y-2">
          <p className="text-ink leading-relaxed">
            当前菜谱动画尚未全部生成完成，可点击继续补全剩余步骤。
          </p>
          <button
            type="button"
            disabled={isResuming}
            onClick={onResumeRecipe}
            className="w-full h-9 rounded-btn bg-vermilion hover:bg-vermilion-deep text-cream font-medium text-xs inline-flex items-center justify-center gap-1.5 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isResuming ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>继续生成剩余步骤</span>
          </button>
        </div>
      ) : null}

      {/* Stage 1: Recipe Outline */}
      <div className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-1">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium text-ink">
            <NodeStatusIcon status={nodeTraces.recipe_planner.status} />
            <span>1. 菜谱工序与备料拆解</span>
          </div>
          {formatDurationMs(nodeTraces.recipe_planner.durationMs) ? (
            <span className="text-[11px] text-ink-soft tabular-nums">
              {formatDurationMs(nodeTraces.recipe_planner.durationMs)}
            </span>
          ) : null}
        </div>
        {nodeTraces.recipe_planner.detail ? (
          <p className="pl-6 text-[11px] text-ink-soft">{nodeTraces.recipe_planner.detail}</p>
        ) : null}
      </div>

      {/* Stage 2: Visual Style & Color Palette */}
      <div className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium text-ink">
            <NodeStatusIcon status={nodeTraces.asset_designer.status} />
            <span>2. 灶台配色与食材视觉设定</span>
          </div>
          {formatDurationMs(nodeTraces.asset_designer.durationMs) ? (
            <span className="text-[11px] text-ink-soft tabular-nums">
              {formatDurationMs(nodeTraces.asset_designer.durationMs)}
            </span>
          ) : null}
        </div>

        {visualSpec && paletteEntries.length > 0 ? (
          <div className="pl-6">
            <div className="flex flex-wrap items-center gap-1.5" aria-label="食材视觉色板">
              <Palette className="w-3.5 h-3.5 text-ink-soft shrink-0" aria-hidden="true" />
              {paletteEntries.map(([name, hex]) => (
                <span
                  key={name}
                  title={name}
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full border border-ink-line bg-studio-bg text-[10px] text-ink-soft"
                >
                  <span
                    className="w-2.5 h-2.5 rounded-full border border-ink/20 shrink-0"
                    style={{ backgroundColor: hex }}
                  />
                  <span className="max-w-[72px] truncate">{name}</span>
                </span>
              ))}
            </div>
          </div>
        ) : null}
      </div>

      {/* Stage 3: Step-by-Step Interactive Animations */}
      <div className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium text-ink">
            <NodeStatusIcon status={stepGenNodeStatus} />
            <span>3. 分步交互动画绘制</span>
          </div>
          {totalStepsCount > 0 ? (
            <span className="px-2 py-0.5 rounded-full bg-paper-deep text-[11px] text-ink font-medium tabular-nums">
              {readyStepsCount}/{totalStepsCount} 就绪
            </span>
          ) : null}
        </div>

        {sortedTraces.length === 0 ? (
          <p className="pl-6 text-[11px] text-ink-soft leading-relaxed">
            输入想学的菜肴后，AI 主厨将为你逐一绘制分步烹饪动画与交互手账。
          </p>
        ) : (
          <ul className="space-y-2 pt-0.5">
            {sortedTraces.map((trace) => {
              const stepMeta = stepMetaByIndex.get(trace.stepIndex);
              const badge = getStepStatusBadge(trace);
              const isSelected = trace.stepIndex === currentStepIndex;

              return (
                <li
                  key={trace.stepIndex}
                  className={`rounded-xl border p-2.5 transition-colors ${
                    isSelected
                      ? "border-vermilion bg-paper-deep/70"
                      : "border-ink-line bg-studio-bg"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={() => onSelectStep(trace.stepIndex)}
                      className="min-w-0 flex items-center gap-1.5 text-left hover:text-vermilion transition-colors"
                    >
                      <span className="font-serif-cn font-black text-vermilion tabular-nums shrink-0">
                        {String(trace.stepIndex).padStart(2, "0")}
                      </span>
                      {stepMeta ? (
                        <span className="px-1.5 py-0.2 rounded bg-paper-deep text-[10px] font-serif-cn font-bold text-ink shrink-0">
                          {stepMeta.actionBadge}
                        </span>
                      ) : null}
                      <span className="font-medium text-ink truncate">
                        {stepMeta?.title ?? `第 ${trace.stepIndex} 步烹饪画面`}
                      </span>
                    </button>

                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-medium shrink-0 tabular-nums ${badge.className}`}
                    >
                      {badge.spinning ? (
                        <Loader2 className="w-2.5 h-2.5 animate-spin" aria-hidden="true" />
                      ) : null}
                      <span>{badge.label}</span>
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Stage 4: Finalizing */}
      <div className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-1">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium text-ink">
            <NodeStatusIcon status={nodeTraces.finalizer.status} />
            <span>4. 灶台手账整理完成</span>
          </div>
          {formatDurationMs(nodeTraces.finalizer.durationMs) ? (
            <span className="text-[11px] text-ink-soft tabular-nums">
              {formatDurationMs(nodeTraces.finalizer.durationMs)}
            </span>
          ) : null}
        </div>
        {nodeTraces.finalizer.detail ? (
          <p className="pl-6 text-[11px] text-ink-soft">{nodeTraces.finalizer.detail}</p>
        ) : null}
      </div>
    </section>
  );
}
