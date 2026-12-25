import { useCallback, useEffect, useReducer, useRef } from "react";
import { useReducedMotion } from "framer-motion";
import { StudioSplitLayout } from "./components/layout/StudioSplitLayout";
import { ChefInstructionCard } from "./components/stage-right/ChefInstructionCard";
import { IngredientChecklist } from "./components/stage-right/IngredientChecklist";
import { StepRail } from "./components/stage-right/StepRail";
import { TransportBar } from "./components/stage-right/TransportBar";
import { WokAnimationStage } from "./components/stage-right/WokAnimationStage";
import { AgentTraceStream } from "./components/studio-left/AgentTraceStream";
import { PromptComposer } from "./components/studio-left/PromptComposer";
import { RecipeHistoryDrawer } from "./components/studio-left/RecipeHistoryDrawer";
import {
  loadCheckedIngredients,
  saveCheckedIngredients,
} from "./hooks/useIngredientStorage";
import { useKeyboardShortcuts } from "./hooks/useKeyboardShortcuts";
import {
  parseRecipeIdFromPathname,
  buildRecipePathname,
  useRecipeRouter,
} from "./hooks/useRecipeRouter";
import { useStepTimelineEngine } from "./hooks/useStepTimelineEngine";
import {
  fetchRecipeManifest,
  fetchRecipeSummaries,
  invalidateSvgCache,
} from "./services/api";
import {
  streamRecipeGeneration,
  streamRecipeResume,
} from "./services/sseClient";
import {
  INITIAL_STUDIO_STATE,
  studioReducer,
} from "./store/studioStore";
import type { SSEEnvelope, StepAssetReadyPayload } from "./types/agent-events";

const BUILTIN_PRESET_ID = "rcp_preset_gongbaojiding";

export function App() {
  const [state, dispatch] = useReducer(studioReducer, INITIAL_STUDIO_STATE);
  const prefersReducedMotion = Boolean(useReducedMotion());
  const streamAbortRef = useRef<AbortController | null>(null);

  const refreshSummaries = useCallback(async () => {
    try {
      const summaries = await fetchRecipeSummaries();
      dispatch({ type: "SET_RECIPE_SUMMARIES", summaries });
      return summaries;
    } catch {
      return [];
    }
  }, []);

  const loadPersistedRecipe = useCallback(
    async (recipeId: string, updateRouteMode?: "push" | "replace" | "none") => {
      streamAbortRef.current?.abort();
      streamAbortRef.current = null;

      dispatch({ type: "LOAD_MANIFEST_START" });
      try {
        const manifest = await fetchRecipeManifest(recipeId);
        const savedChecks = loadCheckedIngredients(manifest.recipeId);
        dispatch({
          type: "LOAD_MANIFEST_SUCCESS",
          manifest,
          checkedIngredientIds: savedChecks,
        });

        if (updateRouteMode === "push") {
          window.history.pushState(
            { recipeId: manifest.recipeId },
            "",
            buildRecipePathname(manifest.recipeId),
          );
        } else if (updateRouteMode === "replace") {
          window.history.replaceState(
            { recipeId: manifest.recipeId },
            "",
            buildRecipePathname(manifest.recipeId),
          );
        }
      } catch (err) {
        dispatch({
          type: "LOAD_MANIFEST_ERROR",
          error: err instanceof Error ? err.message : "加载菜谱失败",
        });
      }
    },
    [],
  );

  const handlePopStateRoute = useCallback(
    (routeRecipeId: string | null) => {
      const targetId = routeRecipeId ?? BUILTIN_PRESET_ID;
      void loadPersistedRecipe(targetId, "none");
    },
    [loadPersistedRecipe],
  );

  const { pushRecipeRoute } = useRecipeRouter(handlePopStateRoute);

  // Initial Hydration: restore `/recipes/:id` permalink or auto-load built-in Kung Pao Chicken preset
  useEffect(() => {
    let cancelled = false;

    const bootstrap = async () => {
      const routeId = parseRecipeIdFromPathname(window.location.pathname);
      const summaries = await refreshSummaries();
      if (cancelled) return;

      if (routeId) {
        await loadPersistedRecipe(routeId, "none");
        return;
      }

      const presetItem =
        summaries.find((item) => item.recipeId === BUILTIN_PRESET_ID) ??
        summaries.find((item) => item.isPreset) ??
        summaries[0];

      if (presetItem && !cancelled) {
        await loadPersistedRecipe(presetItem.recipeId, "none");
      }
    };

    void bootstrap();
    return () => {
      cancelled = true;
      streamAbortRef.current?.abort();
    };
  }, [loadPersistedRecipe, refreshSummaries]);

  // Persist ingredient checklist changes per recipe in localStorage
  const activeRecipeId = state.activeRecipe?.recipeId;
  useEffect(() => {
    if (!activeRecipeId) return;
    saveCheckedIngredients(activeRecipeId, state.checkedIngredientIds);
  }, [activeRecipeId, state.checkedIngredientIds]);

  const handleSseEvent = useCallback(
    (envelope: SSEEnvelope) => {
      if (envelope.event === "session_created") {
        pushRecipeRoute(envelope.recipeId);
      } else if (envelope.event === "step_asset_ready") {
        const assetPayload = envelope.payload as unknown as StepAssetReadyPayload;
        if (assetPayload.svgUrl) {
          invalidateSvgCache(assetPayload.svgUrl);
        }
      }

      dispatch({ type: "SSE_EVENT_RECEIVED", envelope });

      if (
        envelope.event === "generation_completed" ||
        envelope.event === "generation_failed"
      ) {
        void refreshSummaries();
      }
    },
    [pushRecipeRoute, refreshSummaries],
  );

  const handleSubmitPrompt = useCallback(
    (prompt: string) => {
      streamAbortRef.current?.abort();
      const controller = new AbortController();
      streamAbortRef.current = controller;

      dispatch({ type: "GENERATION_START", prompt });

      void streamRecipeGeneration(
        prompt,
        {
          onEvent: handleSseEvent,
          onError: (err) => {
            dispatch({ type: "STREAM_ERROR", error: err.message });
            void refreshSummaries();
          },
        },
        controller.signal,
      );
    },
    [handleSseEvent, refreshSummaries],
  );

  const handleResumeRecipe = useCallback(() => {
    if (
      !activeRecipeId ||
      state.activeRecipe?.isPreset ||
      state.activeRecipe?.isOwner === false
    ) {
      return;
    }
    streamAbortRef.current?.abort();
    const controller = new AbortController();
    streamAbortRef.current = controller;

    dispatch({ type: "RESUME_START" });

    void streamRecipeResume(
      activeRecipeId,
      { retryFallbackSteps: false },
      {
        onEvent: handleSseEvent,
        onError: (err) => {
          dispatch({ type: "STREAM_ERROR", error: err.message });
          void refreshSummaries();
        },
      },
      controller.signal,
    );
  }, [
    activeRecipeId,
    state.activeRecipe?.isPreset,
    state.activeRecipe?.isOwner,
    handleSseEvent,
    refreshSummaries,
  ]);

  const handleStopGeneration = useCallback(() => {
    streamAbortRef.current?.abort();
    streamAbortRef.current = null;
    dispatch({ type: "GENERATION_ABORTED" });
    void refreshSummaries();
  }, [refreshSummaries]);

  const steps = state.activeRecipe?.outline.steps ?? [];
  const totalSteps = Math.max(steps.length, 1);
  const currentStep = steps.find((s) => s.stepIndex === state.currentStepIndex);
  const currentAsset = state.activeRecipe?.stepAssets[state.currentStepIndex];
  const effectivePhase = currentAsset ? state.stepPhase : "generating";
  const currentAssetVersion = state.assetVersionByStep[state.currentStepIndex] ?? 1;
  const currentStepTrace = state.stepTraces[state.currentStepIndex];

  const readySet = new Set(
    Object.keys(state.activeRecipe?.stepAssets ?? {}).map((k) => Number(k)),
  );

  const durationSec = currentAsset?.timeline.defaultDurationSec ?? 3.6;
  const stepKey = `${activeRecipeId ?? "init"}:${state.currentStepIndex}:v${currentAssetVersion}`;

  const handleTimelineComplete = useCallback(() => {
    dispatch({ type: "STEP_PLAYBACK_COMPLETED" });
  }, []);

  const { progressMv, seek, restart } = useStepTimelineEngine({
    stepKey,
    phase: effectivePhase,
    durationSec,
    playbackSpeed: state.playbackSpeed,
    reducedMotion: prefersReducedMotion,
    onComplete: handleTimelineComplete,
  });

  const canPrev = state.currentStepIndex > 1;
  const canNext = state.currentStepIndex < steps.length;
  const isLastStep = steps.length > 0 && state.currentStepIndex >= steps.length;

  const handlePrevStep = useCallback(() => {
    if (state.currentStepIndex <= 1) return;
    dispatch({ type: "SELECT_STEP", stepIndex: state.currentStepIndex - 1 });
  }, [state.currentStepIndex]);

  const handleNextStep = useCallback(() => {
    if (state.currentStepIndex >= steps.length) return;
    dispatch({ type: "SELECT_STEP", stepIndex: state.currentStepIndex + 1 });
  }, [state.currentStepIndex, steps.length]);

  const handleReplay = useCallback(() => {
    restart();
    dispatch({ type: "REPLAY_STEP" });
  }, [restart]);

  const handlePrimaryTransportAction = useCallback(() => {
    if (state.stepPhase === "completed") {
      if (!isLastStep) {
        handleNextStep();
      } else {
        handleReplay();
      }
      return;
    }
    dispatch({ type: "TOGGLE_PLAY_PAUSE" });
  }, [state.stepPhase, isLastStep, handleNextStep, handleReplay]);

  const handleSpaceAction = useCallback(() => {
    if (state.stepPhase === "completed") {
      handleReplay();
      return;
    }
    dispatch({ type: "TOGGLE_PLAY_PAUSE" });
  }, [state.stepPhase, handleReplay]);

  const handleSeek = useCallback(
    (ratio: number) => {
      seek(ratio);
      dispatch({ type: "SEEK_PROGRESS", progress: ratio });
    },
    [seek],
  );

  useKeyboardShortcuts({
    onPrevStep: handlePrevStep,
    onNextStep: handleNextStep,
    onSpaceAction: handleSpaceAction,
    disabled: steps.length === 0,
  });

  return (
    <StudioSplitLayout
      recipeId={activeRecipeId}
      recipeTitle={state.activeRecipe?.outline.title}
      isGenerating={state.isGenerating}
      readyStepCount={readySet.size}
      totalStepCount={steps.length}
      isSidebarCollapsed={state.isLeftSidebarCollapsed}
      isMobileDrawerOpen={state.isMobileDrawerOpen}
      mobileTab={state.mobileTab}
      onToggleSidebar={() => dispatch({ type: "TOGGLE_LEFT_SIDEBAR" })}
      onSetMobileDrawer={(open) => dispatch({ type: "SET_MOBILE_DRAWER", open })}
      onChangeMobileTab={(tab) => dispatch({ type: "SET_MOBILE_TAB", tab })}
      leftPane={
        <>
          <PromptComposer
            isGenerating={state.isGenerating}
            onSubmitPrompt={handleSubmitPrompt}
            onStopGeneration={handleStopGeneration}
          />
          <AgentTraceStream
            nodeTraces={state.nodeTraces}
            stepTraces={Object.values(state.stepTraces)}
            steps={steps}
            visualSpec={state.activeRecipe?.visualSpec}
            metrics={state.generationMetrics}
            generationStartedAtMs={state.generationStartedAtMs}
            generationBaseElapsedMs={state.generationBaseElapsedMs}
            currentStepIndex={state.currentStepIndex}
            recipeStatus={state.activeRecipe?.status}
            isPreset={state.activeRecipe?.isPreset}
            isOwner={state.activeRecipe?.isOwner ?? true}
            isGenerating={state.isGenerating}
            isResuming={state.isResuming}
            streamError={state.streamError}
            streamErrorPhase={state.streamErrorPhase}
            onSelectStep={(stepIndex) => {
              dispatch({ type: "SELECT_STEP", stepIndex });
              dispatch({ type: "SET_MOBILE_TAB", tab: "stage" });
              dispatch({ type: "SET_MOBILE_DRAWER", open: false });
            }}
            onResumeRecipe={handleResumeRecipe}
          />
          <RecipeHistoryDrawer
            items={state.recipeSummaries}
            activeRecipeId={activeRecipeId}
            isLoading={state.isLoadingManifest}
            onSelectRecipe={(recipeId) => {
              void loadPersistedRecipe(recipeId, "push");
              dispatch({ type: "SET_MOBILE_TAB", tab: "stage" });
              dispatch({ type: "SET_MOBILE_DRAWER", open: false });
            }}
          />
        </>
      }
      rightPane={
        <div className="max-w-[1160px] mx-auto space-y-7">
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
            <div className="xl:col-span-7">
              <WokAnimationStage
                recipeId={activeRecipeId}
                stepIndex={state.currentStepIndex}
                totalSteps={totalSteps}
                stepTitle={currentStep?.title}
                heatLevel={currentStep?.heatLevel ?? "medium"}
                svgUrl={currentAsset?.svgUrl}
                assetVersion={currentAssetVersion}
                timeline={currentAsset?.timeline}
                stepTrace={currentStepTrace}
                phase={effectivePhase}
                progressMv={progressMv}
                reducedMotion={prefersReducedMotion}
                onTriggerHotspot={() => dispatch({ type: "TRIGGER_HOTSPOT" })}
                onTogglePlayPause={() => dispatch({ type: "TOGGLE_PLAY_PAUSE" })}
                onReplay={handleReplay}
              />
              <TransportBar
                phase={effectivePhase}
                speed={state.playbackSpeed}
                progressMv={progressMv}
                durationSec={durationSec}
                durationLabel={currentStep?.durationLabel ?? "单步交互就绪"}
                canPrev={canPrev}
                canNext={canNext}
                isLastStep={isLastStep}
                onPrimaryAction={handlePrimaryTransportAction}
                onPrevStep={handlePrevStep}
                onNextStep={handleNextStep}
                onReplay={handleReplay}
                onSeek={handleSeek}
                onChangeSpeed={(speed) =>
                  dispatch({ type: "SET_PLAYBACK_SPEED", speed })
                }
              />
            </div>

            <div className="xl:col-span-5">
              <ChefInstructionCard
                outline={state.activeRecipe?.outline}
                step={currentStep}
              />
            </div>
          </div>

          <StepRail
            steps={steps}
            currentStepIndex={state.currentStepIndex}
            readyStepIndices={readySet}
            completedStepIndices={state.completedStepIndices}
            progressMv={progressMv}
            onSelectStep={(stepIndex) =>
              dispatch({ type: "SELECT_STEP", stepIndex })
            }
          />

          <IngredientChecklist
            ingredients={state.activeRecipe?.outline.ingredients ?? []}
            checkedIds={state.checkedIngredientIds}
            onToggleIngredient={(ingredientId) =>
              dispatch({ type: "TOGGLE_INGREDIENT", ingredientId })
            }
            onResetAll={() =>
              dispatch({ type: "SET_CHECKED_INGREDIENTS", checkedIds: {} })
            }
          />
        </div>
      }
    />
  );
}
