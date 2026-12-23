import { useEffect, useState } from "react";
import { AnimatePresence, type MotionValue, motion } from "framer-motion";
import { Flame, Loader2, RotateCcw, Sparkles } from "lucide-react";
import { fetchSvgMarkup } from "../../services/api";
import type { StepSandboxTrace } from "../../types/agent-events";
import type { HeatLevel } from "../../types/recipe";
import type { StepInteractionPhase, StepTimeline } from "../../types/timeline";
import { type ParsedSvgScene, parseAndSanitizeSvgScene } from "../../utils/svgSceneParser";
import { AnimatedSvgScene } from "./AnimatedSvgScene";
import { HotspotOverlay } from "./HotspotOverlay";

export interface WokAnimationStageProps {
  recipeId?: string;
  stepIndex: number;
  totalSteps: number;
  stepTitle?: string;
  heatLevel: HeatLevel;
  svgUrl?: string;
  assetVersion?: number;
  timeline?: StepTimeline;
  stepTrace?: StepSandboxTrace;
  phase: StepInteractionPhase;
  progressMv: MotionValue<number>;
  reducedMotion: boolean;
  onTriggerHotspot: () => void;
  onTogglePlayPause: () => void;
  onReplay: () => void;
}

const HEAT_META: Record<
  HeatLevel,
  { label: string; badgeClass: string; glowStyle: string }
> = {
  none: {
    label: "无火 · 备料",
    badgeClass: "text-cream/80 border-cream/15",
    glowStyle:
      "radial-gradient(circle at 50% 62%, rgba(120, 96, 82, 0.16) 0%, rgba(27, 20, 18, 0) 68%)",
  },
  low: {
    label: "小火慢推",
    badgeClass: "text-chili-gold border-chili-gold/30",
    glowStyle:
      "radial-gradient(circle at 50% 66%, rgba(226, 163, 38, 0.18) 0%, rgba(27, 20, 18, 0) 68%)",
  },
  medium: {
    label: "中火煸香",
    badgeClass: "text-chili-gold border-chili-gold/45",
    glowStyle:
      "radial-gradient(circle at 50% 66%, rgba(226, 132, 32, 0.26) 0%, rgba(27, 20, 18, 0) 70%)",
  },
  high: {
    label: "猛火急炒",
    badgeClass: "text-[#FF9E5E] border-vermilion/60",
    glowStyle:
      "radial-gradient(circle at 50% 66%, rgba(198, 58, 28, 0.36) 0%, rgba(27, 20, 18, 0) 72%)",
  },
};

function formatGeneratingHint(stepIndex: number, trace?: StepSandboxTrace): string {
  const num = String(stepIndex).padStart(2, "0");
  if (!trace) {
    return `正在等候第 ${num} 步进入 Python 矢量沙箱...`;
  }
  switch (trace.status) {
    case "planning":
      return `正在规划第 ${num} 步视觉图层与动作分镜...`;
    case "coding":
      return `正在编写第 ${num} 步 Python drawsvg 矢量脚本...`;
    case "running_sandbox":
      return `正在受限沙箱执行第 ${num} 步矢量脚本 (第 ${trace.attempt} 次)...`;
    case "retrying":
      return `第 ${num} 步沙箱捕获异常，正在自愈修复重试 (第 ${trace.attempt} 次)...`;
    case "failed":
      return `第 ${num} 步矢量生成遇到问题，可在左侧点击断点续生`;
    default:
      return `正在生成第 ${num} 步分层矢量场景...`;
  }
}

export function WokAnimationStage({
  recipeId = "studio",
  stepIndex,
  totalSteps,
  stepTitle,
  heatLevel,
  svgUrl,
  assetVersion = 1,
  timeline,
  stepTrace,
  phase,
  progressMv,
  reducedMotion,
  onTriggerHotspot,
  onTogglePlayPause,
  onReplay,
}: WokAnimationStageProps) {
  const [parsedScene, setParsedScene] = useState<ParsedSvgScene | null>(null);
  const [svgError, setSvgError] = useState<string | null>(null);
  const [isLoadingSvg, setIsLoadingSvg] = useState<boolean>(false);
  const [isHotspotHovered, setIsHotspotHovered] = useState<boolean>(false);

  useEffect(() => {
    setIsHotspotHovered(false);
  }, [recipeId, stepIndex, phase]);

  useEffect(() => {
    if (!svgUrl) {
      setParsedScene(null);
      setSvgError(null);
      setIsLoadingSvg(false);
      return;
    }

    const controller = new AbortController();
    setIsLoadingSvg(true);
    setSvgError(null);

    const scopePrefix = `${recipeId}_s${String(stepIndex).padStart(2, "0")}_v${assetVersion}`;
    fetchSvgMarkup(svgUrl, {
      signal: controller.signal,
      bypassCache: assetVersion > 1,
    })
      .then((rawXml) => {
        if (controller.signal.aborted) return;
        const ast = parseAndSanitizeSvgScene(rawXml, scopePrefix);
        setParsedScene(ast);
        setIsLoadingSvg(false);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setParsedScene(null);
        setSvgError(err instanceof Error ? err.message : "矢量场景解析失败");
        setIsLoadingSvg(false);
      });

    return () => controller.abort();
  }, [svgUrl, recipeId, stepIndex, assetVersion]);

  const heatMeta = HEAT_META[heatLevel] ?? HEAT_META.medium;
  const isReadyToRender = Boolean(parsedScene && timeline && !svgError);
  const stageSceneKey = `${recipeId}-step-${stepIndex}-v${assetVersion}`;

  return (
    <div
      className="relative aspect-[640/460] w-full rounded-stage bg-ink text-cream shadow-stage overflow-hidden select-none border border-ink-line/20"
      aria-label={stepTitle ? `灶台动画舞台：第 ${stepIndex} 步 ${stepTitle}` : "灶台动画舞台"}
    >
      {/* Heat-reactive inner radial stove glow */}
      <div
        className="absolute inset-0 pointer-events-none transition-all duration-500"
        style={{ background: heatMeta.glowStyle }}
      />

      {/* Top-Left Step Counter Pill */}
      <div className="absolute top-3.5 left-4 sm:top-4 sm:left-5 z-20 px-3 py-1 rounded-full bg-stage-surface/90 border border-cream/15 text-xs font-serif-cn font-black tracking-wider tabular-nums text-cream">
        STEP {String(stepIndex).padStart(2, "0")} / {String(Math.max(totalSteps, 1)).padStart(2, "0")}
      </div>

      {/* Top-Right Heat Level Pill */}
      <div
        className={`absolute top-3.5 right-4 sm:top-4 sm:right-5 z-20 inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-stage-surface/90 border text-xs font-medium ${heatMeta.badgeClass}`}
      >
        {heatLevel !== "none" ? <Flame className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /> : null}
        <span>{heatMeta.label}</span>
      </div>

      {/* 300ms Non-Blocking Step Cross-Fade Viewport */}
      <AnimatePresence initial={false} mode="sync">
        <motion.div
          key={isReadyToRender ? stageSceneKey : `${stageSceneKey}-skeleton`}
          initial={reducedMotion ? { opacity: 0 } : { opacity: 0, y: 4 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.3, ease: [0.2, 0.7, 0.2, 1] }}
          className="absolute inset-0"
        >
          {isReadyToRender && parsedScene && timeline ? (
            <svg
              viewBox={parsedScene.viewBox}
              className="w-full h-full block"
              role="img"
              aria-label={
                stepTitle
                  ? `第 ${stepIndex} 步「${stepTitle}」交互式矢量烹饪场景`
                  : "交互式灶台烹饪矢量场景"
              }
            >
              <AnimatedSvgScene
                scene={parsedScene}
                timeline={timeline}
                phase={phase}
                progressMv={progressMv}
                reducedMotion={reducedMotion}
                isHotspotHovered={isHotspotHovered}
                onHotspotHoverChange={setIsHotspotHovered}
                onTriggerHotspot={onTriggerHotspot}
              />
              <HotspotOverlay
                hotspot={timeline.hotspot}
                phase={phase}
                reducedMotion={reducedMotion}
                isHovered={isHotspotHovered}
                onHoverChange={setIsHotspotHovered}
                onTrigger={onTriggerHotspot}
              />
            </svg>
          ) : (
            /* Generating / Loading Vector Wok Wireframe Skeleton */
            <div className="w-full h-full flex flex-col items-center justify-center relative px-6 text-center">
              <svg
                viewBox="0 0 640 460"
                className="absolute inset-0 w-full h-full opacity-85"
                aria-hidden="true"
              >
                <path d="M56,396 L584,396" stroke="#3C2B22" strokeWidth="2" />
                <motion.ellipse
                  cx="320"
                  cy="265"
                  rx="154"
                  ry="108"
                  fill="#231915"
                  stroke="#6E584B"
                  strokeWidth="3"
                  strokeDasharray="10 6"
                  animate={
                    reducedMotion
                      ? { opacity: 0.85 }
                      : { opacity: [0.55, 0.95, 0.55], scale: [0.99, 1.01, 0.99] }
                  }
                  transition={{ duration: 2.2, repeat: Infinity, ease: "easeInOut" }}
                  style={{ transformBox: "fill-box", transformOrigin: "center" }}
                />
                <ellipse
                  cx="320"
                  cy="270"
                  rx="102"
                  ry="70"
                  fill="none"
                  stroke="#E2A326"
                  strokeOpacity="0.28"
                  strokeWidth="1.5"
                />
                <path
                  d="M472,276 L544,298"
                  stroke="#5A473D"
                  strokeWidth="12"
                  strokeLinecap="round"
                />
              </svg>

              <div className="relative z-10 max-w-sm rounded-card bg-stage-surface/92 border border-cream/15 px-5 py-4 space-y-2">
                <div className="inline-flex items-center gap-2 text-xs text-chili-gold font-medium">
                  {svgError ? (
                    <span>场景加载异常</span>
                  ) : (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden="true" />
                      <span>{isLoadingSvg ? "正在挂载分层矢量图层..." : "Python 沙箱实时绘图中"}</span>
                    </>
                  )}
                </div>
                <p className="text-xs text-cream/85 leading-relaxed">
                  {svgError ?? formatGeneratingHint(stepIndex, stepTrace)}
                </p>
              </div>
            </div>
          )}
        </motion.div>
      </AnimatePresence>

      {/* Bottom Interactive Prompt / Playback Status Capsule */}
      <div className="absolute bottom-3.5 sm:bottom-4 inset-x-4 z-20 flex justify-center pointer-events-none">
        {isReadyToRender && timeline ? (
          phase === "awaiting_action" ? (
            <button
              type="button"
              onClick={onTriggerHotspot}
              onMouseEnter={() => setIsHotspotHovered(true)}
              onMouseLeave={() => setIsHotspotHovered(false)}
              aria-label={timeline.hotspot.label}
              className="pointer-events-auto min-h-[40px] max-w-full px-4 py-2 rounded-full bg-stage-surface/95 border border-chili-gold/75 hover:border-chili-gold text-xs text-cream shadow-md flex items-center gap-2 transition-transform hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold"
            >
              <span className="w-2 h-2 rounded-full bg-chili-gold animate-pulse shrink-0" />
              <span className="truncate">{timeline.hotspot.label}</span>
            </button>
          ) : phase === "playing" || phase === "paused" ? (
            <button
              type="button"
              onClick={onTogglePlayPause}
              aria-label={phase === "playing" ? "暂停当前步骤动画" : "继续播放当前步骤动画"}
              className="pointer-events-auto min-h-[36px] px-3.5 py-1.5 rounded-full bg-stage-surface/85 border border-cream/20 hover:border-cream/40 text-xs text-cream/90 flex items-center gap-2 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold"
            >
              <span
                className={`w-2 h-2 rounded-full shrink-0 ${
                  phase === "playing" ? "bg-chili-gold" : "bg-cream/50"
                }`}
              />
              <span>
                {phase === "playing" ? "烹饪动作演示中 · 点击暂停" : "动作已暂停 · 点击继续"}
              </span>
            </button>
          ) : phase === "completed" ? (
            <button
              type="button"
              onClick={onReplay}
              aria-label="重播本步烹饪动作"
              className="pointer-events-auto min-h-[38px] px-4 py-1.5 rounded-full bg-stage-surface/90 border border-jade/70 hover:border-chili-gold text-xs text-cream flex items-center gap-1.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold"
            >
              <RotateCcw className="w-3.5 h-3.5 text-chili-gold" aria-hidden="true" />
              <span>本步动作已完成 · 点击重播</span>
            </button>
          ) : null
        ) : !svgUrl && !isLoadingSvg ? (
          <div className="px-4 py-1.5 rounded-full bg-stage-surface/85 border border-cream/15 text-xs text-cream/75 inline-flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-chili-gold" aria-hidden="true" />
            <span>首步沙箱完成后即刻解锁画布点击交互</span>
          </div>
        ) : null}
      </div>
    </div>
  );
}
