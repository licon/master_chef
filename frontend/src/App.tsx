import { useState } from "react";
import { StudioSplitLayout } from "./components/layout/StudioSplitLayout";
import { AgentTraceStream } from "./components/studio-left/AgentTraceStream";
import { PromptComposer } from "./components/studio-left/PromptComposer";
import { RecipeHistoryDrawer } from "./components/studio-left/RecipeHistoryDrawer";
import { ChefInstructionCard } from "./components/stage-right/ChefInstructionCard";
import { IngredientChecklist } from "./components/stage-right/IngredientChecklist";
import { StepRail } from "./components/stage-right/StepRail";
import { TransportBar } from "./components/stage-right/TransportBar";
import { WokAnimationStage } from "./components/stage-right/WokAnimationStage";
import { INITIAL_STUDIO_STATE, type StudioState } from "./store/studioStore";

export function App() {
  const [state, setState] = useState<StudioState>(INITIAL_STUDIO_STATE);

  const steps = state.activeRecipe?.outline.steps ?? [];
  const currentStep = steps.find((s) => s.stepIndex === state.currentStepIndex);
  const currentAsset = state.activeRecipe?.stepAssets[state.currentStepIndex];
  const readySet = new Set(
    Object.keys(state.activeRecipe?.stepAssets ?? {}).map((k) => Number(k)),
  );

  return (
    <StudioSplitLayout
      recipeTitle={state.activeRecipe?.outline.title}
      isSidebarCollapsed={state.isLeftSidebarCollapsed}
      onToggleSidebar={() =>
        setState((prev) => ({
          ...prev,
          isLeftSidebarCollapsed: !prev.isLeftSidebarCollapsed,
        }))
      }
      leftPane={
        <>
          <PromptComposer
            isGenerating={state.isGenerating}
            onSubmitPrompt={() => {
              /* Wired to streamRecipeGeneration in Milestone 3 */
            }}
          />
          <AgentTraceStream traces={Object.values(state.stepTraces)} />
          <RecipeHistoryDrawer
            items={[]}
            activeRecipeId={state.activeRecipe?.recipeId}
            onSelectRecipe={() => {
              /* Wired to fetchRecipeManifest in Milestone 2/3 */
            }}
          />
        </>
      }
      rightPane={
        <div className="max-w-[1160px] mx-auto space-y-7">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            <div className="lg:col-span-7">
              <WokAnimationStage
                stepIndex={state.currentStepIndex}
                totalSteps={Math.max(steps.length, 1)}
                heatLevel={currentStep?.heatLevel ?? "medium"}
                svgUrl={currentAsset?.svgUrl}
                timeline={currentAsset?.timeline}
                phase={state.stepPhase}
                onTriggerHotspot={() =>
                  setState((prev) => ({ ...prev, stepPhase: "playing" }))
                }
              />
              <TransportBar
                phase={state.stepPhase}
                speed={state.playbackSpeed}
                durationLabel={currentStep?.durationLabel ?? "单步交互就绪"}
                onPrimaryAction={() =>
                  setState((prev) => ({
                    ...prev,
                    stepPhase: prev.stepPhase === "playing" ? "paused" : "playing",
                  }))
                }
                onPrevStep={() =>
                  setState((prev) => ({
                    ...prev,
                    currentStepIndex: Math.max(1, prev.currentStepIndex - 1),
                    stepPhase: "awaiting_action",
                  }))
                }
                onNextStep={() =>
                  setState((prev) => ({
                    ...prev,
                    currentStepIndex: Math.min(
                      Math.max(steps.length, 1),
                      prev.currentStepIndex + 1,
                    ),
                    stepPhase: "awaiting_action",
                  }))
                }
                onReplay={() =>
                  setState((prev) => ({ ...prev, stepPhase: "playing" }))
                }
                onChangeSpeed={(speed) =>
                  setState((prev) => ({ ...prev, playbackSpeed: speed }))
                }
              />
            </div>

            <div className="lg:col-span-5">
              <ChefInstructionCard step={currentStep} />
            </div>
          </div>

          <StepRail
            steps={steps}
            currentStepIndex={state.currentStepIndex}
            readyStepIndices={readySet}
            onSelectStep={(stepIndex) =>
              setState((prev) => ({
                ...prev,
                currentStepIndex: stepIndex,
                stepPhase: "awaiting_action",
              }))
            }
          />

          <IngredientChecklist
            ingredients={state.activeRecipe?.outline.ingredients ?? []}
            checkedIds={state.checkedIngredientIds}
            onToggleIngredient={(id) =>
              setState((prev) => ({
                ...prev,
                checkedIngredientIds: {
                  ...prev.checkedIngredientIds,
                  [id]: !prev.checkedIngredientIds[id],
                },
              }))
            }
          />
        </div>
      }
    />
  );
}
