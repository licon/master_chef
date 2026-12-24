/**
 * Recipe outline, ingredients, visual spec, scene sub-plan, and persisted manifest contracts.
 * Strictly aligned with `backend/app/schemas/recipe.py`.
 */

import type {
  AmbientLayerLoop,
  LayerKeyframe,
  StepHotspot,
  StepTimeline,
  TrackEasing,
} from "./timeline";

export type HeatLevel = "none" | "low" | "medium" | "high";
export type IngredientGroupType = "main" | "side" | "sauce";
export type PlannedLayerRole = "vessel" | "ambient" | "hotspot_target" | "animated_prop";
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

export interface PlannedLayerSpec {
  layerId: string;
  role: PlannedLayerRole;
  visualElements: string;
  primaryColors: string[];
  restCenter: [number, number];
}

export interface PlannedMotionBeat {
  layerId: string;
  ease: TrackEasing;
  keyframes: LayerKeyframe[];
}

export interface StepScenePlan {
  stepIndex: number;
  sceneOverview: string;
  staticBackdropNotes: string;
  layers: PlannedLayerSpec[];
  hotspot: StepHotspot;
  ambientLayers: AmbientLayerLoop[];
  motionBeats: PlannedMotionBeat[];
  defaultDurationSec: number;
}

export interface StepAssetBundle {
  stepIndex: number;
  svgUrl: string;
  timeline: StepTimeline;
  scenePlan?: StepScenePlan | null;
  pythonCode: string;
  executionMs: number;
  retryCount: number;
  isFallback?: boolean;
}

export interface GenerationMetrics {
  elapsedMs: number;
  inputTokens: number;
  outputTokens: number;
  totalTokens: number;
  llmCalls: number;
  isEstimated?: boolean;
}

export interface RecipeManifest {
  recipeId: string;
  sourcePrompt: string;
  status: RecipeBuildStatus;
  isPreset: boolean;
  isOwner?: boolean;
  createdAt: string;
  outline: RecipeOutline;
  visualSpec: VisualSpec | null;
  stepAssets: Record<number, StepAssetBundle>;
  metrics?: GenerationMetrics | null;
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
