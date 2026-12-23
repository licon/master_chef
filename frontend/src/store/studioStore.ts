import type { StepSandboxTrace } from "../types/agent-events";
import type { RecipeManifest } from "../types/recipe";
import type { PlaybackSpeed, StepInteractionPhase } from "../types/timeline";

/**
 * Canonical studio state shape driving both left AI trace pane and right Wok stage.
 */
export interface StudioState {
  isLeftSidebarCollapsed: boolean;
  isGenerating: boolean;
  activeRecipe: RecipeManifest | null;
  currentStepIndex: number;
  stepPhase: StepInteractionPhase;
  playbackSpeed: PlaybackSpeed;
  checkedIngredientIds: Record<string, boolean>;
  stepTraces: Record<number, StepSandboxTrace>;
}

export const INITIAL_STUDIO_STATE: StudioState = {
  isLeftSidebarCollapsed: false,
  isGenerating: false,
  activeRecipe: null,
  currentStepIndex: 1,
  stepPhase: "awaiting_action",
  playbackSpeed: 1,
  checkedIngredientIds: {},
  stepTraces: {},
};
