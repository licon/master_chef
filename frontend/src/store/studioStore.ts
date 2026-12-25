import type {
  GenerationCompletedPayload,
  GenerationFailedPayload,
  GlobalNodeId,
  GlobalNodeTrace,
  MetricsUpdatedPayload,
  NodeStatusPayload,
  RecipeOutlineReadyPayload,
  SSEEnvelope,
  SessionCreatedPayload,
  StepAssetReadyPayload,
  StepCodeGeneratedPayload,
  StepSandboxErrorPayload,
  StepSandboxTrace,
  VisualSpecReadyPayload,
} from "../types/agent-events";
import type {
  GenerationMetrics,
  RecipeManifest,
  RecipeSummary,
  StepAssetBundle,
} from "../types/recipe";
import type { PlaybackSpeed, StepInteractionPhase } from "../types/timeline";

export type MobileStudioTab = "stage" | "studio";
export type StreamErrorPhase = "load_manifest" | "pre_session" | "stream";

export function getStreamErrorTitle(phase?: StreamErrorPhase | null): string {
  if (phase === "load_manifest") {
    return "菜谱加载失败";
  }
  if (phase === "pre_session") {
    return "暂无法发起新生成任务";
  }
  return "菜谱生成中断";
}

/**
 * Canonical studio state shape driving both left AI trace pane and right Wok stage.
 */
export interface StudioState {
  isLeftSidebarCollapsed: boolean;
  isMobileDrawerOpen: boolean;
  mobileTab: MobileStudioTab;
  isGenerating: boolean;
  isResuming: boolean;
  /** True between GENERATION_START and the first `session_created` SSE event */
  awaitingNewSession?: boolean;
  isLoadingManifest: boolean;
  activeRecipe: RecipeManifest | null;
  recipeSummaries: RecipeSummary[];
  currentStepIndex: number;
  stepPhase: StepInteractionPhase;
  playbackSpeed: PlaybackSpeed;
  checkedIngredientIds: Record<string, boolean>;
  completedStepIndices: Record<number, boolean>;
  nodeTraces: Record<GlobalNodeId, GlobalNodeTrace>;
  stepTraces: Record<number, StepSandboxTrace>;
  /** Incremented whenever a step asset arrives so regenerated SVGs bypass stale cache */
  assetVersionByStep: Record<number, number>;
  /** Cumulative task duration & LLM token usage for the active recipe */
  generationMetrics: GenerationMetrics | null;
  /** Client wall-clock timestamp (`Date.now()`) when the active SSE stream started */
  generationStartedAtMs: number | null;
  /** Previously persisted elapsed duration carried into a breakpoint resume session */
  generationBaseElapsedMs: number;
  streamError: string | null;
  streamErrorPhase?: StreamErrorPhase | null;
}

export function createZeroMetrics(): GenerationMetrics {
  return {
    elapsedMs: 0,
    inputTokens: 0,
    outputTokens: 0,
    totalTokens: 0,
    llmCalls: 0,
    isEstimated: false,
  };
}

export function formatTaskElapsedMs(ms: number): string {
  const safeMs = Math.max(0, Math.round(ms));
  if (safeMs >= 60_000) {
    const mins = Math.floor(safeMs / 60_000);
    const secs = Math.floor((safeMs % 60_000) / 1000);
    return `${mins}m ${String(secs).padStart(2, "0")}s`;
  }
  return `${(safeMs / 1000).toFixed(1)}s`;
}

export function formatTokenCount(
  totalTokens: number,
  isEstimated = false,
  isPending = false,
): string {
  if (totalTokens <= 0 && isPending) {
    return "-- tok";
  }
  const safeTokens = Math.max(0, Math.round(totalTokens));
  const prefix = isEstimated && safeTokens > 0 ? "~" : "";
  if (safeTokens >= 1_000_000) {
    return `${prefix}${(safeTokens / 1_000_000).toFixed(2)}M tok`;
  }
  if (safeTokens >= 1_000) {
    return `${prefix}${(safeTokens / 1_000).toFixed(1)}k tok`;
  }
  return `${prefix}${safeTokens} tok`;
}

export function formatExactTokenNumber(tokens: number, isEstimated = false): string {
  const safeTokens = Math.max(0, Math.round(tokens));
  const prefix = isEstimated && safeTokens > 0 ? "~" : "";
  return `${prefix}${safeTokens.toLocaleString("en-US")}`;
}

export function formatMetricsTooltip(
  elapsedMs: number,
  metrics?: GenerationMetrics | null,
): string {
  const durationPart = `总耗时 ${formatTaskElapsedMs(elapsedMs)}`;
  if (!metrics || (metrics.totalTokens <= 0 && metrics.llmCalls <= 0)) {
    return `${durationPart} · 等待模型返回 Token 统计`;
  }
  const approx = metrics.isEstimated ? "≈" : "";
  const estNote = metrics.isEstimated ? " · 含估算" : "";
  return `${durationPart} · 消耗 ${approx}${metrics.totalTokens.toLocaleString("en-US")} tokens（输入 ${metrics.inputTokens.toLocaleString("en-US")} / 输出 ${metrics.outputTokens.toLocaleString("en-US")} · ${metrics.llmCalls} 次模型调用${estNote}）`;
}

function freezeActiveMetrics(state: StudioState): GenerationMetrics | null {
  const liveElapsed =
    state.generationStartedAtMs !== null
      ? state.generationBaseElapsedMs + Math.max(0, Date.now() - state.generationStartedAtMs)
      : (state.generationMetrics?.elapsedMs ?? state.generationBaseElapsedMs);
  if (state.generationMetrics) {
    return {
      ...state.generationMetrics,
      elapsedMs: Math.max(state.generationMetrics.elapsedMs, liveElapsed),
    };
  }
  if (liveElapsed > 0) {
    return {
      ...createZeroMetrics(),
      elapsedMs: liveElapsed,
    };
  }
  return null;
}

export function createInitialNodeTraces(
  status: GlobalNodeTrace["status"] = "idle",
): Record<GlobalNodeId, GlobalNodeTrace> {
  return {
    recipe_planner: { node: "recipe_planner", status },
    asset_designer: { node: "asset_designer", status },
    finalizer: { node: "finalizer", status },
  };
}

export const INITIAL_STUDIO_STATE: StudioState = {
  isLeftSidebarCollapsed: false,
  isMobileDrawerOpen: false,
  mobileTab: "stage",
  isGenerating: false,
  isResuming: false,
  awaitingNewSession: false,
  isLoadingManifest: false,
  activeRecipe: null,
  recipeSummaries: [],
  currentStepIndex: 1,
  stepPhase: "awaiting_action",
  playbackSpeed: 1,
  checkedIngredientIds: {},
  completedStepIndices: {},
  nodeTraces: createInitialNodeTraces("idle"),
  stepTraces: {},
  assetVersionByStep: {},
  generationMetrics: null,
  generationStartedAtMs: null,
  generationBaseElapsedMs: 0,
  streamError: null,
  streamErrorPhase: null,
};

export type StudioAction =
  | { type: "TOGGLE_LEFT_SIDEBAR" }
  | { type: "SET_MOBILE_DRAWER"; open: boolean }
  | { type: "SET_MOBILE_TAB"; tab: MobileStudioTab }
  | { type: "SET_RECIPE_SUMMARIES"; summaries: RecipeSummary[] }
  | { type: "LOAD_MANIFEST_START" }
  | {
      type: "LOAD_MANIFEST_SUCCESS";
      manifest: RecipeManifest;
      checkedIngredientIds?: Record<string, boolean>;
    }
  | { type: "LOAD_MANIFEST_ERROR"; error: string }
  | { type: "GENERATION_START"; prompt: string }
  | { type: "RESUME_START" }
  | { type: "GENERATION_ABORTED" }
  | { type: "STREAM_ERROR"; error: string }
  | { type: "SSE_EVENT_RECEIVED"; envelope: SSEEnvelope }
  | { type: "SELECT_STEP"; stepIndex: number }
  | { type: "TRIGGER_HOTSPOT" }
  | { type: "TOGGLE_PLAY_PAUSE" }
  | { type: "REPLAY_STEP" }
  | { type: "STEP_PLAYBACK_COMPLETED" }
  | { type: "SEEK_PROGRESS"; progress: number }
  | { type: "SET_PLAYBACK_SPEED"; speed: PlaybackSpeed }
  | { type: "SET_CHECKED_INGREDIENTS"; checkedIds: Record<string, boolean> }
  | { type: "TOGGLE_INGREDIENT"; ingredientId: string };

function buildTracesFromManifest(manifest: RecipeManifest): {
  nodeTraces: Record<GlobalNodeId, GlobalNodeTrace>;
  stepTraces: Record<number, StepSandboxTrace>;
} {
  const isDone =
    manifest.status === "completed" || manifest.status === "partial_completed";
  const nodeTraces: Record<GlobalNodeId, GlobalNodeTrace> = {
    recipe_planner: {
      node: "recipe_planner",
      status: manifest.outline.steps.length > 0 ? "completed" : "idle",
      detail: `${manifest.outline.steps.length} 步工序 · ${manifest.outline.ingredients.length} 项备料`,
    },
    asset_designer: {
      node: "asset_designer",
      status: manifest.visualSpec ? "completed" : isDone ? "completed" : "idle",
    },
    finalizer: {
      node: "finalizer",
      status: isDone ? "completed" : manifest.status === "failed" ? "failed" : "idle",
    },
  };

  const stepTraces: Record<number, StepSandboxTrace> = {};
  for (const step of manifest.outline.steps) {
    const bundle: StepAssetBundle | undefined = manifest.stepAssets[step.stepIndex];
    if (bundle) {
      stepTraces[step.stepIndex] = {
        stepIndex: step.stepIndex,
        status: bundle.isFallback ? "fallback_ready" : "ready",
        attempt: (bundle.retryCount ?? 0) + 1,
        sceneOverview: bundle.scenePlan?.sceneOverview,
        isFallback: Boolean(bundle.isFallback),
        pythonCode: bundle.pythonCode,
        errorHistory: [],
        executionMs: bundle.executionMs,
        retryCount: bundle.retryCount,
      };
    } else {
      stepTraces[step.stepIndex] = {
        stepIndex: step.stepIndex,
        status: manifest.status === "failed" ? "failed" : "pending",
        attempt: 0,
        errorHistory: [],
      };
    }
  }

  return { nodeTraces, stepTraces };
}

function upsertStepTrace(
  traces: Record<number, StepSandboxTrace>,
  stepIndex: number,
  patch: Partial<StepSandboxTrace>,
): Record<number, StepSandboxTrace> {
  const existing: StepSandboxTrace = traces[stepIndex] ?? {
    stepIndex,
    status: "pending",
    attempt: 0,
    errorHistory: [],
  };
  return {
    ...traces,
    [stepIndex]: {
      ...existing,
      ...patch,
    },
  };
}

function reduceSseEvent(state: StudioState, envelope: SSEEnvelope): StudioState {
  const { event, recipeId } = envelope;

  switch (event) {
    case "session_created": {
      const payload = envelope.payload as unknown as SessionCreatedPayload;
      const isResumed = Boolean(payload.resumed);
      const nowMs = Date.now();
      if (isResumed && state.activeRecipe?.recipeId === recipeId) {
        const seededMetrics =
          payload.metrics ?? state.generationMetrics ?? state.activeRecipe.metrics ?? null;
        return {
          ...state,
          isGenerating: true,
          isResuming: true,
          awaitingNewSession: false,
          streamError: null,
          streamErrorPhase: null,
          generationMetrics: seededMetrics,
          generationStartedAtMs: state.generationStartedAtMs ?? nowMs,
          generationBaseElapsedMs: seededMetrics?.elapsedMs ?? state.generationBaseElapsedMs,
          activeRecipe: {
            ...state.activeRecipe,
            status: "generating",
            isOwner: true,
            metrics: seededMetrics,
          },
        };
      }

      const initialMetrics = payload.metrics ?? createZeroMetrics();
      return {
        ...state,
        isGenerating: true,
        isResuming: isResumed,
        awaitingNewSession: false,
        streamError: null,
        streamErrorPhase: null,
        currentStepIndex: 1,
        stepPhase: "generating",
        completedStepIndices: {},
        checkedIngredientIds: {},
        nodeTraces: createInitialNodeTraces("idle"),
        stepTraces: {},
        generationMetrics: initialMetrics,
        generationStartedAtMs: state.generationStartedAtMs ?? nowMs,
        generationBaseElapsedMs: isResumed ? initialMetrics.elapsedMs : 0,
        activeRecipe: {
          recipeId,
          sourcePrompt: payload.prompt ?? "",
          status: "generating",
          isPreset: false,
          isOwner: true,
          createdAt: envelope.timestamp,
          outline: {
            title: "正在规划菜谱工序...",
            subtitle: payload.prompt ?? "",
            cuisineTag: "AI 主厨定制中",
            totalTimeLabel: "计算中",
            ingredients: [],
            steps: [],
          },
          visualSpec: null,
          stepAssets: {},
          metrics: initialMetrics,
        },
      };
    }

    case "metrics_updated": {
      const payload = envelope.payload as unknown as MetricsUpdatedPayload;
      if (!payload.metrics) return state;
      return {
        ...state,
        generationMetrics: payload.metrics,
        activeRecipe: state.activeRecipe
          ? {
              ...state.activeRecipe,
              metrics: payload.metrics,
            }
          : null,
      };
    }

    case "node_status": {
      const payload = envelope.payload as unknown as NodeStatusPayload;
      if (payload.node === "step_planner" && payload.stepIndex !== undefined) {
        const idx = payload.stepIndex;
        if (payload.status === "started") {
          return {
            ...state,
            stepTraces: upsertStepTrace(state.stepTraces, idx, {
              status: "planning",
            }),
          };
        }
        return {
          ...state,
          stepTraces: upsertStepTrace(state.stepTraces, idx, {
            status: "coding",
            planDurationMs: payload.durationMs,
            isFallbackPlan: payload.isFallbackPlan,
            sceneOverview: payload.scenePlan?.sceneOverview,
          }),
        };
      }

      const globalNode = payload.node as GlobalNodeId;
      if (!(globalNode in state.nodeTraces)) {
        return state;
      }

      const mappedStatus: GlobalNodeTrace["status"] =
        payload.status === "started"
          ? "running"
          : payload.status === "completed"
            ? "completed"
            : "failed";

      const detail =
        globalNode === "recipe_planner" && payload.stepCount
          ? `共拆解 ${payload.stepCount} 步核心工序`
          : globalNode === "finalizer" && payload.totalSteps !== undefined
            ? `已完成 ${payload.readySteps ?? 0} / ${payload.totalSteps} 步烹饪画面`
            : state.nodeTraces[globalNode].detail;

      return {
        ...state,
        nodeTraces: {
          ...state.nodeTraces,
          [globalNode]: {
            node: globalNode,
            status: mappedStatus,
            durationMs: payload.durationMs ?? state.nodeTraces[globalNode].durationMs,
            detail,
          },
        },
      };
    }

    case "recipe_outline_ready": {
      const payload = envelope.payload as unknown as RecipeOutlineReadyPayload;
      const outline = payload.outline;
      const nextStepTraces = { ...state.stepTraces };
      for (const step of outline.steps) {
        if (!nextStepTraces[step.stepIndex]) {
          nextStepTraces[step.stepIndex] = {
            stepIndex: step.stepIndex,
            status: "pending",
            attempt: 0,
            errorHistory: [],
          };
        }
      }

      const prevAssets = state.activeRecipe?.stepAssets ?? {};
      const currentReady = Boolean(prevAssets[state.currentStepIndex]);

      return {
        ...state,
        nodeTraces: {
          ...state.nodeTraces,
          recipe_planner: {
            ...state.nodeTraces.recipe_planner,
            status: "completed",
            detail: `${outline.steps.length} 步工序 · ${outline.ingredients.length} 项备料`,
          },
        },
        stepTraces: nextStepTraces,
        stepPhase: currentReady ? state.stepPhase : "generating",
        activeRecipe: {
          recipeId,
          sourcePrompt: state.activeRecipe?.sourcePrompt ?? outline.title,
          status: "generating",
          isPreset: false,
          isOwner: state.activeRecipe?.isOwner ?? true,
          createdAt: state.activeRecipe?.createdAt ?? envelope.timestamp,
          outline,
          visualSpec: state.activeRecipe?.visualSpec ?? null,
          stepAssets: prevAssets,
          metrics: state.generationMetrics ?? state.activeRecipe?.metrics ?? null,
        },
      };
    }

    case "visual_spec_ready": {
      const payload = envelope.payload as unknown as VisualSpecReadyPayload;
      if (!state.activeRecipe) return state;
      return {
        ...state,
        nodeTraces: {
          ...state.nodeTraces,
          asset_designer: {
            ...state.nodeTraces.asset_designer,
            status: "completed",
          },
        },
        activeRecipe: {
          ...state.activeRecipe,
          visualSpec: payload.visualSpec,
        },
      };
    }

    case "step_code_generated": {
      const payload = envelope.payload as unknown as StepCodeGeneratedPayload;
      return {
        ...state,
        stepTraces: upsertStepTrace(state.stepTraces, payload.stepIndex, {
          status: payload.attempt > 1 ? "retrying" : "running_sandbox",
          attempt: payload.attempt,
          pythonCode: payload.pythonCode,
        }),
      };
    }

    case "step_sandbox_error": {
      const payload = envelope.payload as unknown as StepSandboxErrorPayload;
      const existing = state.stepTraces[payload.stepIndex];
      const nextHistory = [
        ...(existing?.errorHistory ?? []),
        {
          attempt: payload.attempt,
          errorStage: payload.errorStage,
          error: payload.error,
          willRetry: payload.willRetry,
          executionMs: payload.executionMs,
        },
      ];
      return {
        ...state,
        stepTraces: upsertStepTrace(state.stepTraces, payload.stepIndex, {
          status: payload.willRetry ? "retrying" : "failed",
          attempt: payload.attempt,
          lastError: payload.error,
          errorHistory: nextHistory,
        }),
      };
    }

    case "step_asset_ready": {
      const payload = envelope.payload as unknown as StepAssetReadyPayload;
      if (!state.activeRecipe) return state;

      const stepIdx = payload.stepIndex;
      const bundle: StepAssetBundle = {
        stepIndex: stepIdx,
        svgUrl: payload.svgUrl,
        timeline: payload.timeline,
        scenePlan: payload.scenePlan ?? null,
        pythonCode: payload.pythonCode,
        executionMs: payload.executionMs,
        retryCount: payload.retryCount,
        isFallback: Boolean(payload.isFallback),
      };

      const nextStepAssets = {
        ...state.activeRecipe.stepAssets,
        [stepIdx]: bundle,
      };
      const nextAssetVersion = (state.assetVersionByStep[stepIdx] ?? 0) + 1;

      // Progressive Play (TTFI): Unlock current step immediately if user was waiting on it!
      const shouldUnlockActiveStage =
        stepIdx === state.currentStepIndex && state.stepPhase === "generating";

      return {
        ...state,
        activeRecipe: {
          ...state.activeRecipe,
          stepAssets: nextStepAssets,
        },
        assetVersionByStep: {
          ...state.assetVersionByStep,
          [stepIdx]: nextAssetVersion,
        },
        stepPhase: shouldUnlockActiveStage ? "awaiting_action" : state.stepPhase,
        stepTraces: upsertStepTrace(state.stepTraces, stepIdx, {
          status: bundle.isFallback ? "fallback_ready" : "ready",
          attempt: (bundle.retryCount ?? 0) + 1,
          sceneOverview:
            bundle.scenePlan?.sceneOverview ?? state.stepTraces[stepIdx]?.sceneOverview,
          isFallback: Boolean(bundle.isFallback),
          pythonCode: bundle.pythonCode || state.stepTraces[stepIdx]?.pythonCode,
          executionMs: bundle.executionMs,
          retryCount: bundle.retryCount,
        }),
      };
    }

    case "generation_completed": {
      const payload = envelope.payload as unknown as GenerationCompletedPayload;
      const finalMetrics = payload.metrics ?? freezeActiveMetrics(state);
      return {
        ...state,
        isGenerating: false,
        isResuming: false,
        generationMetrics: finalMetrics,
        generationStartedAtMs: null,
        generationBaseElapsedMs: finalMetrics?.elapsedMs ?? 0,
        nodeTraces: {
          ...state.nodeTraces,
          finalizer: {
            ...state.nodeTraces.finalizer,
            status: "completed",
            detail: `已就绪 ${payload.readySteps} / ${payload.totalSteps} 步`,
          },
        },
        activeRecipe: state.activeRecipe
          ? {
              ...state.activeRecipe,
              status: payload.status,
              metrics: finalMetrics,
            }
          : null,
      };
    }

    case "generation_failed": {
      const payload = envelope.payload as unknown as GenerationFailedPayload;
      const finalMetrics = payload.metrics ?? freezeActiveMetrics(state);
      return {
        ...state,
        isGenerating: false,
        isResuming: false,
        awaitingNewSession: false,
        generationMetrics: finalMetrics,
        generationStartedAtMs: null,
        generationBaseElapsedMs: finalMetrics?.elapsedMs ?? 0,
        streamError: payload.error || "菜谱动画生成过程中发生异常",
        streamErrorPhase: "stream",
        nodeTraces: {
          ...state.nodeTraces,
          finalizer: {
            ...state.nodeTraces.finalizer,
            status: "failed",
          },
        },
        activeRecipe: state.activeRecipe
          ? {
              ...state.activeRecipe,
              status: "failed",
              metrics: finalMetrics,
            }
          : null,
      };
    }

    default:
      return state;
  }
}

export function studioReducer(state: StudioState, action: StudioAction): StudioState {
  switch (action.type) {
    case "TOGGLE_LEFT_SIDEBAR":
      return {
        ...state,
        isLeftSidebarCollapsed: !state.isLeftSidebarCollapsed,
      };

    case "SET_MOBILE_DRAWER":
      return {
        ...state,
        isMobileDrawerOpen: action.open,
      };

    case "SET_MOBILE_TAB":
      return {
        ...state,
        mobileTab: action.tab,
      };

    case "SET_RECIPE_SUMMARIES":
      return {
        ...state,
        recipeSummaries: action.summaries,
      };

    case "LOAD_MANIFEST_START":
      return {
        ...state,
        isLoadingManifest: true,
        awaitingNewSession: false,
        streamError: null,
        streamErrorPhase: null,
      };

    case "LOAD_MANIFEST_SUCCESS": {
      const { manifest, checkedIngredientIds } = action;
      const { nodeTraces, stepTraces } = buildTracesFromManifest(manifest);
      const firstStepHasAsset = Boolean(manifest.stepAssets[1]);
      return {
        ...state,
        isLoadingManifest: false,
        isGenerating: false,
        isResuming: false,
        awaitingNewSession: false,
        streamError: null,
        streamErrorPhase: null,
        activeRecipe: manifest,
        currentStepIndex: 1,
        stepPhase: firstStepHasAsset ? "awaiting_action" : "generating",
        completedStepIndices: {},
        checkedIngredientIds: checkedIngredientIds ?? {},
        nodeTraces,
        stepTraces,
        generationMetrics: manifest.metrics ?? null,
        generationStartedAtMs: null,
        generationBaseElapsedMs: manifest.metrics?.elapsedMs ?? 0,
      };
    }

    case "LOAD_MANIFEST_ERROR":
      return {
        ...state,
        isLoadingManifest: false,
        awaitingNewSession: false,
        streamError: action.error,
        streamErrorPhase: "load_manifest",
      };

    case "GENERATION_START":
      return {
        ...state,
        isGenerating: true,
        isResuming: false,
        awaitingNewSession: true,
        streamError: null,
        streamErrorPhase: null,
        isMobileDrawerOpen: false,
        nodeTraces: {
          ...createInitialNodeTraces("idle"),
          recipe_planner: { node: "recipe_planner", status: "running" },
        },
        stepTraces: {},
        completedStepIndices: {},
        generationMetrics: createZeroMetrics(),
        generationStartedAtMs: Date.now(),
        generationBaseElapsedMs: 0,
      };

    case "RESUME_START": {
      const baseElapsed =
        state.generationMetrics?.elapsedMs ?? state.activeRecipe?.metrics?.elapsedMs ?? 0;
      const baseMetrics = state.generationMetrics ??
        state.activeRecipe?.metrics ?? {
          ...createZeroMetrics(),
          elapsedMs: baseElapsed,
        };
      return {
        ...state,
        isGenerating: true,
        isResuming: true,
        awaitingNewSession: false,
        streamError: null,
        streamErrorPhase: null,
        generationMetrics: baseMetrics,
        generationStartedAtMs: Date.now(),
        generationBaseElapsedMs: baseElapsed,
      };
    }

    case "GENERATION_ABORTED": {
      if (state.awaitingNewSession) {
        const restored = state.activeRecipe
          ? buildTracesFromManifest(state.activeRecipe)
          : { nodeTraces: createInitialNodeTraces("idle"), stepTraces: {} };
        const prevMetrics = state.activeRecipe?.metrics ?? null;
        return {
          ...state,
          isGenerating: false,
          isResuming: false,
          awaitingNewSession: false,
          nodeTraces: restored.nodeTraces,
          stepTraces: restored.stepTraces,
          generationMetrics: prevMetrics,
          generationStartedAtMs: null,
          generationBaseElapsedMs: prevMetrics?.elapsedMs ?? 0,
        };
      }
      const frozen = freezeActiveMetrics(state);
      const settledNodes: Record<GlobalNodeId, GlobalNodeTrace> = {
        recipe_planner:
          state.nodeTraces.recipe_planner.status === "running"
            ? { ...state.nodeTraces.recipe_planner, status: "idle" }
            : state.nodeTraces.recipe_planner,
        asset_designer:
          state.nodeTraces.asset_designer.status === "running"
            ? { ...state.nodeTraces.asset_designer, status: "idle" }
            : state.nodeTraces.asset_designer,
        finalizer:
          state.nodeTraces.finalizer.status === "running"
            ? { ...state.nodeTraces.finalizer, status: "idle" }
            : state.nodeTraces.finalizer,
      };
      return {
        ...state,
        isGenerating: false,
        isResuming: false,
        awaitingNewSession: false,
        nodeTraces: settledNodes,
        generationMetrics: frozen,
        generationStartedAtMs: null,
        generationBaseElapsedMs: frozen?.elapsedMs ?? 0,
      };
    }

    case "STREAM_ERROR": {
      if (state.awaitingNewSession) {
        const restored = state.activeRecipe
          ? buildTracesFromManifest(state.activeRecipe)
          : { nodeTraces: createInitialNodeTraces("idle"), stepTraces: {} };
        const prevMetrics = state.activeRecipe?.metrics ?? null;
        return {
          ...state,
          isGenerating: false,
          isResuming: false,
          awaitingNewSession: false,
          streamError: action.error,
          streamErrorPhase: "pre_session",
          nodeTraces: restored.nodeTraces,
          stepTraces: restored.stepTraces,
          generationMetrics: prevMetrics,
          generationStartedAtMs: null,
          generationBaseElapsedMs: prevMetrics?.elapsedMs ?? 0,
        };
      }
      const frozen = freezeActiveMetrics(state);
      const failedNodes: Record<GlobalNodeId, GlobalNodeTrace> = {
        recipe_planner:
          state.nodeTraces.recipe_planner.status === "running"
            ? { ...state.nodeTraces.recipe_planner, status: "failed" }
            : state.nodeTraces.recipe_planner,
        asset_designer:
          state.nodeTraces.asset_designer.status === "running"
            ? { ...state.nodeTraces.asset_designer, status: "failed" }
            : state.nodeTraces.asset_designer,
        finalizer:
          state.nodeTraces.finalizer.status === "running"
            ? { ...state.nodeTraces.finalizer, status: "failed" }
            : state.nodeTraces.finalizer,
      };
      return {
        ...state,
        isGenerating: false,
        isResuming: false,
        awaitingNewSession: false,
        streamError: action.error,
        streamErrorPhase: "stream",
        nodeTraces: failedNodes,
        generationMetrics: frozen,
        generationStartedAtMs: null,
        generationBaseElapsedMs: frozen?.elapsedMs ?? 0,
      };
    }

    case "SSE_EVENT_RECEIVED":
      return reduceSseEvent(state, action.envelope);

    case "SELECT_STEP": {
      const steps = state.activeRecipe?.outline.steps ?? [];
      if (steps.length === 0) return state;
      const clampedIndex = Math.max(1, Math.min(steps.length, action.stepIndex));
      const hasAsset = Boolean(state.activeRecipe?.stepAssets[clampedIndex]);
      return {
        ...state,
        currentStepIndex: clampedIndex,
        stepPhase: hasAsset ? "awaiting_action" : "generating",
      };
    }

    case "TRIGGER_HOTSPOT": {
      const hasAsset = Boolean(state.activeRecipe?.stepAssets[state.currentStepIndex]);
      if (!hasAsset) return state;
      return {
        ...state,
        stepPhase: "playing",
      };
    }

    case "TOGGLE_PLAY_PAUSE": {
      const hasAsset = Boolean(state.activeRecipe?.stepAssets[state.currentStepIndex]);
      if (!hasAsset) return state;
      if (state.stepPhase === "playing") {
        return { ...state, stepPhase: "paused" };
      }
      if (state.stepPhase === "paused" || state.stepPhase === "awaiting_action") {
        return { ...state, stepPhase: "playing" };
      }
      if (state.stepPhase === "completed") {
        return { ...state, stepPhase: "playing" };
      }
      return state;
    }

    case "REPLAY_STEP": {
      const hasAsset = Boolean(state.activeRecipe?.stepAssets[state.currentStepIndex]);
      if (!hasAsset) return state;
      return {
        ...state,
        stepPhase: "playing",
      };
    }

    case "STEP_PLAYBACK_COMPLETED":
      return {
        ...state,
        stepPhase: "completed",
        completedStepIndices: {
          ...state.completedStepIndices,
          [state.currentStepIndex]: true,
        },
      };

    case "SEEK_PROGRESS": {
      const hasAsset = Boolean(state.activeRecipe?.stepAssets[state.currentStepIndex]);
      if (!hasAsset) return state;
      if (action.progress >= 0.999) {
        return {
          ...state,
          stepPhase: "completed",
          completedStepIndices: {
            ...state.completedStepIndices,
            [state.currentStepIndex]: true,
          },
        };
      }
      if (state.stepPhase === "awaiting_action" || state.stepPhase === "completed") {
        return {
          ...state,
          stepPhase: "paused",
        };
      }
      return state;
    }

    case "SET_PLAYBACK_SPEED":
      return {
        ...state,
        playbackSpeed: action.speed,
      };

    case "SET_CHECKED_INGREDIENTS":
      return {
        ...state,
        checkedIngredientIds: action.checkedIds,
      };

    case "TOGGLE_INGREDIENT":
      return {
        ...state,
        checkedIngredientIds: {
          ...state.checkedIngredientIds,
          [action.ingredientId]: !state.checkedIngredientIds[action.ingredientId],
        },
      };

    default:
      return state;
  }
}
