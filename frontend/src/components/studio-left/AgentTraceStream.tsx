import { useState } from "react";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Circle,
  Code2,
  Copy,
  Loader2,
  Palette,
  RefreshCw,
  Wrench,
} from "lucide-react";
import type {
  GlobalNodeId,
  GlobalNodeStatus,
  GlobalNodeTrace,
  StepSandboxTrace,
  StepTraceStatus,
} from "../../types/agent-events";
import type {
  RecipeBuildStatus,
  RecipeStepSpec,
  VisualSpec,
} from "../../types/recipe";

export interface AgentTraceStreamProps {
  nodeTraces: Record<GlobalNodeId, GlobalNodeTrace>;
  stepTraces: StepSandboxTrace[];
  steps?: RecipeStepSpec[];
  visualSpec?: VisualSpec | null;
  currentStepIndex: number;
  recipeStatus?: RecipeBuildStatus;
  isPreset?: boolean;
  isGenerating: boolean;
  isResuming: boolean;
  streamError: string | null;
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
        label: trace.executionMs ? `就绪 · ${trace.executionMs}ms` : "校验就绪",
        className: "bg-jade/15 text-jade border-jade/35",
      };
    case "fallback_ready":
      return {
        label: "安全模板兜底",
        className: "bg-chili-gold/20 text-ink border-chili-gold/50",
      };
    case "retrying":
      return {
        label: `自愈重试 #${trace.attempt}`,
        className: "bg-chili-gold/20 text-ink border-chili-gold/60",
        spinning: true,
      };
    case "running_sandbox":
      return {
        label: `沙箱执行 #${trace.attempt}`,
        className: "bg-chili-gold/15 text-ink border-chili-gold/40",
        spinning: true,
      };
    case "coding":
      return {
        label: "编写 drawsvg",
        className: "bg-paper-deep text-ink-soft border-ink-line",
        spinning: true,
      };
    case "planning":
      return {
        label: "规划分镜",
        className: "bg-paper-deep text-ink-soft border-ink-line",
        spinning: true,
      };
    case "failed":
      return {
        label: "执行异常",
        className: "bg-vermilion/12 text-vermilion border-vermilion/35",
      };
    default:
      return {
        label: "等待调度",
        className: "bg-paper text-ink-soft/80 border-ink-line",
      };
  }
}

function StepCodeCopyButton({ code }: { code: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      // Clipboard unavailable
    }
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      aria-label="复制当前步骤 Python 矢量源码"
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-stage-surface text-[11px] text-cream/85 hover:text-cream border border-cream/15"
    >
      {copied ? (
        <>
          <Check className="w-3 h-3 text-chili-gold" aria-hidden="true" />
          <span>已复制</span>
        </>
      ) : (
        <>
          <Copy className="w-3 h-3" aria-hidden="true" />
          <span>复制代码</span>
        </>
      )}
    </button>
  );
}

export function AgentTraceStream({
  nodeTraces,
  stepTraces,
  steps = [],
  visualSpec,
  currentStepIndex,
  recipeStatus,
  isPreset = false,
  isGenerating,
  isResuming,
  streamError,
  onSelectStep,
  onResumeRecipe,
}: AgentTraceStreamProps) {
  const sortedTraces = [...stepTraces].sort((a, b) => a.stepIndex - b.stepIndex);
  const stepMetaByIndex = new Map<number, RecipeStepSpec>();
  for (const s of steps) {
    stepMetaByIndex.set(s.stepIndex, s);
  }

  const readyStepsCount = sortedTraces.filter(
    (t) => t.status === "ready" || t.status === "fallback_ready",
  ).length;
  const totalStepsCount = Math.max(steps.length, sortedTraces.length);
  const hasFallbackSteps = sortedTraces.some((t) => t.isFallback || t.status === "fallback_ready");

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
    (recipeStatus === "generating" ||
      recipeStatus === "partial_completed" ||
      recipeStatus === "failed" ||
      hasFallbackSteps ||
      hasIncompleteSteps);

  const paletteEntries = Object.entries(visualSpec?.colorPalette ?? {}).slice(0, 10);

  return (
    <section
      className="flex-1 min-h-0 overflow-y-auto p-4 space-y-3"
      aria-label="LangGraph 执行轨迹与 Python 沙箱透明流"
    >
      <div className="flex items-center justify-between">
        <h2 className="text-xs font-semibold tracking-wider text-ink-soft">
          LangGraph 编排与 Python 沙箱透明流
        </h2>
        {isPreset ? (
          <span className="px-2 py-0.5 rounded-full bg-vermilion/12 text-vermilion text-[11px] font-medium">
            内置标杆资产
          </span>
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
            <span>生成流中断或配置异常</span>
          </div>
          <p className="text-ink-soft leading-relaxed break-words">{streamError}</p>
        </div>
      ) : null}

      {/* Breakpoint Resume / Retry Degraded Steps Action Card */}
      {canShowResumeButton ? (
        <div className="rounded-card border border-chili-gold/65 bg-chili-gold/12 p-3 text-xs space-y-2">
          <p className="text-ink leading-relaxed">
            {recipeStatus === "failed" || recipeStatus === "generating" || hasIncompleteSteps
              ? "检测到本菜谱构建未完成，可从本地 SQLite 检查点继续恢复生成。"
              : "部分步骤已回退至安全兜底模板，可基于持久化检查点单独重跑降级步骤。"}
          </p>
          <button
            type="button"
            disabled={isResuming}
            onClick={onResumeRecipe}
            className="w-full h-9 rounded-btn bg-vermilion hover:bg-vermilion-deep text-cream font-medium text-xs inline-flex items-center justify-center gap-1.5 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isResuming ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>断点续生 / 重试降级步骤</span>
          </button>
        </div>
      ) : null}

      {/* Node 1: RecipePlanner */}
      <div className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-1">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium text-ink">
            <NodeStatusIcon status={nodeTraces.recipe_planner.status} />
            <span>1. 菜谱工序规划 (RecipePlanner)</span>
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

      {/* Node 2: AssetDesigner */}
      <div className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium text-ink">
            <NodeStatusIcon status={nodeTraces.asset_designer.status} />
            <span>2. 共享视觉规范 (AssetDesigner)</span>
          </div>
          {formatDurationMs(nodeTraces.asset_designer.durationMs) ? (
            <span className="text-[11px] text-ink-soft tabular-nums">
              {formatDurationMs(nodeTraces.asset_designer.durationMs)}
            </span>
          ) : null}
        </div>

        {visualSpec ? (
          <div className="pl-6 space-y-2">
            <div className="text-[11px] text-ink-soft tabular-nums">
              画布 {visualSpec.canvasViewbox} · 主器具 {visualSpec.primaryVessel} (中心{" "}
              {Math.round(visualSpec.vesselCenter[0])},{Math.round(visualSpec.vesselCenter[1])})
            </div>

            {paletteEntries.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1.5" aria-label="共享食材视觉色板">
                <Palette className="w-3.5 h-3.5 text-ink-soft shrink-0" aria-hidden="true" />
                {paletteEntries.map(([name, hex]) => (
                  <span
                    key={name}
                    title={`${name}: ${hex}`}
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
            ) : null}
          </div>
        ) : null}
      </div>

      {/* Node 3: Parallel StepGenerator Sandbox Subgraphs */}
      <div className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium text-ink">
            <NodeStatusIcon status={stepGenNodeStatus} />
            <span>3. 分步并行沙箱绘图 (StepGenerator)</span>
          </div>
          {totalStepsCount > 0 ? (
            <span className="px-2 py-0.5 rounded-full bg-paper-deep text-[11px] text-ink font-medium tabular-nums">
              {readyStepsCount}/{totalStepsCount} 就绪
            </span>
          ) : null}
        </div>

        {sortedTraces.length === 0 ? (
          <p className="pl-6 text-[11px] text-ink-soft leading-relaxed">
            提交菜谱需求后，此处将并行流式输出各步骤的 Python drawsvg 几何绘图脚本、沙箱耗时与报错自愈记录。
          </p>
        ) : (
          <ul className="space-y-2 pt-0.5">
            {sortedTraces.map((trace) => {
              const stepMeta = stepMetaByIndex.get(trace.stepIndex);
              const badge = getStepStatusBadge(trace);
              const isSelected = trace.stepIndex === currentStepIndex;
              const isStepReady =
                trace.status === "ready" || trace.status === "fallback_ready";

              return (
                <li
                  key={trace.stepIndex}
                  className={`rounded-xl border p-2.5 space-y-2 transition-colors ${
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
                        {stepMeta?.title ?? `第 ${trace.stepIndex} 步沙箱任务`}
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

                  {/* Self-healing retry badge */}
                  {(trace.retryCount ?? 0) > 0 && isStepReady ? (
                    <div className="inline-flex items-center gap-1 text-[11px] text-ink-soft">
                      <Wrench className="w-3 h-3 text-chili-gold" aria-hidden="true" />
                      <span>经沙箱 AST/DOM 校验自愈重试 {trace.retryCount} 次后通过</span>
                    </div>
                  ) : null}

                  {/* Sandbox Error History Folding Drawer */}
                  {trace.errorHistory.length > 0 ? (
                    <details className="rounded-lg border border-chili-gold/50 bg-chili-gold/10 px-2.5 py-1.5">
                      <summary className="cursor-pointer text-[11px] font-medium text-ink select-none">
                        查看沙箱校验拦截与自愈日志 ({trace.errorHistory.length} 条)
                      </summary>
                      <div className="mt-2 space-y-1.5">
                        {trace.errorHistory.map((errItem) => (
                          <div
                            key={`${errItem.attempt}-${errItem.errorStage}`}
                            className="p-2 rounded bg-ink text-cream font-mono text-[11px] overflow-x-auto space-y-1"
                          >
                            <div className="text-chili-gold">
                              [Attempt {errItem.attempt} · {errItem.errorStage}]{" "}
                              {errItem.willRetry ? "-> 触发 Coder 自愈修复" : "-> 回退安全模板"}
                            </div>
                            <pre className="whitespace-pre-wrap break-words text-cream/90">
                              {errItem.error}
                            </pre>
                          </div>
                        ))}
                      </div>
                    </details>
                  ) : null}

                  {/* Python drawsvg Source Code Drawer */}
                  {trace.pythonCode ? (
                    <details className="group">
                      <summary className="cursor-pointer inline-flex items-center gap-1.5 text-[11px] text-ink-soft hover:text-ink select-none">
                        <Code2 className="w-3.5 h-3.5 text-vermilion" aria-hidden="true" />
                        <span>查看 Python drawsvg 矢量源码</span>
                      </summary>
                      <div className="mt-2 rounded-xl bg-ink text-cream overflow-hidden border border-ink-line/40">
                        <div className="px-3 py-1.5 bg-stage-surface flex items-center justify-between border-b border-cream/10">
                          <span className="font-mono text-[10px] text-cream/70">
                            step_{String(trace.stepIndex).padStart(2, "0")}_scene.py
                          </span>
                          <StepCodeCopyButton code={trace.pythonCode} />
                        </div>
                        <pre className="p-3 font-mono text-[12px] leading-relaxed overflow-x-auto max-h-64">
                          <code>{trace.pythonCode}</code>
                        </pre>
                      </div>
                    </details>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Node 4: Finalizer */}
      <div className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-1">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-medium text-ink">
            <NodeStatusIcon status={nodeTraces.finalizer.status} />
            <span>4. 资产汇总与持久化 (Finalizer)</span>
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
