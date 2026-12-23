import type {
  GenerationCompletedPayload,
  GenerationFailedPayload,
  GlobalNodeId,
  GlobalNodeTrace,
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
import type { RecipeManifest, RecipeSummary, StepAssetBundle } from "../types/recipe";
import type { PlaybackSpeed, StepInteractionPhase } from "../types/timeline";

export type MobileStudioTab = "stage" | "studio";

/**
 * Canonical studio state shape driving both left AI trace pane and right Wok stage.
 */
export interface StudioState {
  isLeftSidebarCollapsed: boolean;
  isMobileDrawerOpen: boolean;
  mobileTab: MobileStudioTab;
  isGenerating: boolean;
  isResuming: boolean;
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
  streamError: string | null;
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
  streamError: null,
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
      if (isResumed && state.activeRecipe?.recipeId === recipeId) {
        return {
          ...state,
          isGenerating: true,
          isResuming: true,
          streamError: null,
          activeRecipe: {
            ...state.activeRecipe,
            status: "generating",
          },
        };
      }

      return {
        ...state,
        isGenerating: true,
        isResuming: isResumed,
        streamError: null,
        currentStepIndex: 1,
        stepPhase: "generating",
        completedStepIndices: {},
        checkedIngredientIds: {},
        nodeTraces: createInitialNodeTraces("idle"),
        stepTraces: {},
        activeRecipe: {
          recipeId,
          sourcePrompt: payload.prompt ?? "",
          status: "generating",
          isPreset: false,
          createdAt: envelope.timestamp,
          outline: {
            title: "正在规划菜谱工序...",
            subtitle: payload.prompt ?? "",
            cuisineTag: "AI 主厨编排中",
            totalTimeLabel: "计算中",
            ingredients: [],
            steps: [],
          },
          visualSpec: null,
          stepAssets: {},
        },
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
            ? `已归档 ${payload.readySteps ?? 0} / ${payload.totalSteps} 步矢量资产`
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
          createdAt: state.activeRecipe?.createdAt ?? envelope.timestamp,
          outline,
          visualSpec: state.activeRecipe?.visualSpec ?? null,
          stepAssets: prevAssets,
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
      return {
        ...state,
        isGenerating: false,
        isResuming: false,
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
            }
          : null,
      };
    }

    case "generation_failed": {
      const payload = envelope.payload as unknown as GenerationFailedPayload;
      return {
        ...state,
        isGenerating: false,
        isResuming: false,
        streamError: payload.error || "菜谱动画生成过程中发生异常",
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
        streamError: null,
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
        streamError: null,
        activeRecipe: manifest,
        currentStepIndex: 1,
        stepPhase: firstStepHasAsset ? "awaiting_action" : "generating",
        completedStepIndices: {},
        checkedIngredientIds: checkedIngredientIds ?? {},
        nodeTraces,
        stepTraces,
      };
    }

    case "LOAD_MANIFEST_ERROR":
      return {
        ...state,
        isLoadingManifest: false,
        streamError: action.error,
      };

    case "GENERATION_START":
      return {
        ...state,
        isGenerating: true,
        isResuming: false,
        streamError: null,
        isMobileDrawerOpen: false,
        nodeTraces: {
          ...createInitialNodeTraces("idle"),
          recipe_planner: { node: "recipe_planner", status: "running" },
        },
        stepTraces: {},
        completedStepIndices: {},
      };

    case "RESUME_START":
      return {
        ...state,
        isGenerating: true,
        isResuming: true,
        streamError: null,
      };

    case "GENERATION_ABORTED":
      return {
        ...state,
        isGenerating: false,
        isResuming: false,
      };

    case "STREAM_ERROR":
      return {
        ...state,
        isGenerating: false,
        isResuming: false,
        streamError: action.error,
      };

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
