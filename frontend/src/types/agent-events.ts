/**
 * Server-Sent Events (SSE) protocol contracts for left-pane LangGraph transparency.
 * Strictly aligned with `backend/app/schemas/events.py`.
 */

export type SSEEventType =
  | "session_created"
  | "node_status"
  | "recipe_outline_ready"
  | "visual_spec_ready"
  | "step_code_generated"
  | "step_sandbox_error"
  | "step_asset_ready"
  | "generation_completed"
  | "generation_failed";

export interface SSEEnvelope<TPayload = Record<string, unknown>> {
  event: SSEEventType;
  recipeId: string;
  timestamp: string;
  payload: TPayload;
}

export interface StepSandboxTrace {
  stepIndex: number;
  status: "pending" | "coding" | "running_sandbox" | "retrying" | "ready" | "failed";
  attempt: number;
  pythonCode?: string;
  lastError?: string;
  executionMs?: number;
}
