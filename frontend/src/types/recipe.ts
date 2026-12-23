/**
 * Recipe outline, ingredients, visual spec, and persisted manifest contracts.
 * Strictly aligned with `backend/app/schemas/recipe.py`.
 */

import type { StepTimeline } from "./timeline";

export type HeatLevel = "none" | "low" | "medium" | "high";
export type IngredientGroupType = "main" | "side" | "sauce";
export type RecipeBuildStatus = "generating" | "completed" | "partial_completed" | "failed";

export interface IngredientItem {
  id: string;
  name: string;
  amount: string;
  group: IngredientGroupType;
}

export interface RecipeStepSpec {
  stepIndex: number;
  actionBadge: string;
  title: string;
  summary: string;
  keyPoints: string[];
  chefTip: string;
  heatLevel: HeatLevel;
  durationLabel: string;
  interactionIntent: string;
}

export interface RecipeOutline {
  title: string;
  subtitle: string;
  cuisineTag: string;
  totalTimeLabel: string;
  ingredients: IngredientItem[];
  steps: RecipeStepSpec[];
}

export interface VisualSpec {
  canvasViewbox: string;
  primaryVessel: "wok" | "pot" | "pan" | "board_and_wok";
  vesselCenter: [number, number];
  vesselRadius: number;
  colorPalette: Record<string, string>;
  sharedLayerConventions: string[];
}

export interface StepAssetBundle {
  stepIndex: number;
  svgUrl: string;
  timeline: StepTimeline;
  pythonCode: string;
  executionMs: number;
  retryCount: number;
}

export interface RecipeManifest {
  recipeId: string;
  sourcePrompt: string;
  status: RecipeBuildStatus;
  isPreset: boolean;
  createdAt: string;
  outline: RecipeOutline;
  visualSpec: VisualSpec | null;
  stepAssets: Record<number, StepAssetBundle>;
}

export interface RecipeSummary {
  recipeId: string;
  title: string;
  subtitle: string;
  stepCount: number;
  status: RecipeBuildStatus;
  isPreset: boolean;
  createdAt: string;
}
