import { withBase } from "./basePath";
import { getClientHeaders } from "./clientSession";
import type { SSEEnvelope } from "../types/agent-events";

export interface StreamCallbacks {
  onEvent: (envelope: SSEEnvelope) => void;
  onError?: (error: Error) => void;
  onComplete?: () => void;
}

export interface ResumeStreamOptions {
  retryFallbackSteps?: boolean;
}

function isAbortError(error: unknown, signal?: AbortSignal): boolean {
  if (signal?.aborted) return true;
  return error instanceof DOMException && error.name === "AbortError";
}

function parseSseFrame(frame: string): SSEEnvelope | null {
  const lines = frame.split("\n");
  const dataChunks: string[] = [];

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    if (!line || line.startsWith(":")) {
      // Empty line or SSE heartbeat comment (e.g. `: ping`)
      continue;
    }
    if (line.startsWith("data:")) {
      dataChunks.push(line.slice(5).trimStart());
    }
  }

  if (dataChunks.length === 0) return null;
  const rawJson = dataChunks.join("\n").trim();
  if (!rawJson) return null;
  return JSON.parse(rawJson) as SSEEnvelope;
}

async function extractStreamHttpError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body?.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
    if (Array.isArray(body?.detail)) {
      return "输入需求格式不符合要求（长度需在 2~300 字之间）";
    }
  } catch {
    // Fallback to HTTP status message
  }
  return `流式生成服务响应异常 (HTTP ${response.status})`;
}

async function consumePostSseStream(
  url: string,
  payload: Record<string, unknown>,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  try {
    const response = await fetch(withBase(url), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
        ...getClientHeaders(),
      },
      body: JSON.stringify(payload),
      signal,
    });

    if (!response.ok || !response.body) {
      throw new Error(await extractStreamHttpError(response));
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        buffer += decoder.decode();
        break;
      }
      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";

      for (const frame of frames) {
        const parsed = parseSseFrame(frame);
        if (parsed) {
          callbacks.onEvent(parsed);
        }
      }
    }

    if (buffer.trim()) {
      const trailing = parseSseFrame(buffer.replace(/\r\n/g, "\n"));
      if (trailing) {
        callbacks.onEvent(trailing);
      }
    }

    if (!signal?.aborted) {
      callbacks.onComplete?.();
    }
  } catch (err) {
    if (isAbortError(err, signal)) {
      return;
    }
    callbacks.onError?.(err instanceof Error ? err : new Error(String(err)));
  }
}

/**
 * POST-based Server-Sent Events stream reader for `/api/v1/recipes/generate`.
 */
export async function streamRecipeGeneration(
  prompt: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  await consumePostSseStream("/api/v1/recipes/generate", { prompt }, callbacks, signal);
}

/**
 * POST-based Server-Sent Events stream reader for `/api/v1/recipes/{recipeId}/resume`.
 */
export async function streamRecipeResume(
  recipeId: string,
  options: ResumeStreamOptions,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  await consumePostSseStream(
    `/api/v1/recipes/${encodeURIComponent(recipeId)}/resume`,
    { retryFallbackSteps: options.retryFallbackSteps ?? true },
    callbacks,
    signal,
  );
}

export { parseSseFrame };
