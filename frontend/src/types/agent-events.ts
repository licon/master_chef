/**
 * Server-Sent Events (SSE) protocol contracts for left-pane LangGraph transparency.
 * Strictly aligned with `backend/app/schemas/events.py` and node emissions.
 */

import type {
  GenerationMetrics,
  RecipeBuildStatus,
  RecipeOutline,
  StepAssetBundle,
  StepScenePlan,
  VisualSpec,
} from "./recipe";

export type SSEEventType =
  | "session_created"
  | "node_status"
  | "metrics_updated"
  | "recipe_outline_ready"
  | "visual_spec_ready"
  | "step_code_generated"
  | "step_sandbox_error"
  | "step_asset_ready"
  | "generation_completed"
  | "generation_failed";

export type GlobalNodeId = "recipe_planner" | "asset_designer" | "finalizer";
export type AgentNodeName = GlobalNodeId | "step_planner";
export type GlobalNodeStatus = "idle" | "running" | "completed" | "failed";

export interface SessionCreatedPayload {
  recipeId: string;
  prompt?: string;
  resumed?: boolean;
  pendingCheckpointNodes?: string[];
  metrics?: GenerationMetrics;
}

export interface MetricsUpdatedPayload {
  metrics: GenerationMetrics;
}

export interface NodeStatusPayload {
  node: AgentNodeName;
  status: "started" | "completed" | "failed";
  stepIndex?: number;
  durationMs?: number;
  stepCount?: number;
  isFallbackPlan?: boolean;
  scenePlan?: StepScenePlan;
  warning?: string;
  finalStatus?: RecipeBuildStatus;
  readySteps?: number;
  totalSteps?: number;
}

export interface RecipeOutlineReadyPayload {
  outline: RecipeOutline;
  resumed?: boolean;
}

export interface VisualSpecReadyPayload {
  visualSpec: VisualSpec;
  resumed?: boolean;
}

export interface StepCodeGeneratedPayload {
  stepIndex: number;
  attempt: number;
  pythonCode: string;
}

export interface StepSandboxErrorPayload {
  stepIndex: number;
  attempt: number;
  errorStage: string;
  error: string;
  willRetry: boolean;
  executionMs: number;
}

export interface StepAssetReadyPayload extends StepAssetBundle {
  resumed?: boolean;
}

export interface GenerationCompletedPayload {
  recipeId: string;
  status: RecipeBuildStatus;
  readySteps: number;
  totalSteps: number;
  recipeUrl: string;
  resumed?: boolean;
  errors?: string[];
  metrics?: GenerationMetrics;
}

export interface GenerationFailedPayload {
  error: string;
  errorType?: string;
  errors?: string[];
  resumed?: boolean;
  metrics?: GenerationMetrics;
}

export interface SSEEnvelope<TPayload = Record<string, unknown>> {
  event: SSEEventType;
  recipeId: string;
  timestamp: string;
  payload: TPayload;
}

export interface GlobalNodeTrace {
  node: GlobalNodeId;
  status: GlobalNodeStatus;
  durationMs?: number;
  detail?: string;
}

export interface SandboxErrorRecord {
  attempt: number;
  errorStage: string;
  error: string;
  willRetry: boolean;
  executionMs: number;
}

export type StepTraceStatus =
  | "pending"
  | "planning"
  | "coding"
  | "running_sandbox"
  | "retrying"
  | "ready"
  | "fallback_ready"
  | "failed";

export interface StepSandboxTrace {
  stepIndex: number;
  status: StepTraceStatus;
  attempt: number;
  sceneOverview?: string;
  isFallbackPlan?: boolean;
  isFallback?: boolean;
  pythonCode?: string;
  lastError?: string;
  errorHistory: SandboxErrorRecord[];
  executionMs?: number;
  planDurationMs?: number;
  retryCount?: number;
}
