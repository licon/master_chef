import type { SSEEnvelope } from "../types/agent-events";

export interface StreamCallbacks {
  onEvent: (envelope: SSEEnvelope) => void;
  onError?: (error: Error) => void;
  onComplete?: () => void;
}

/**
 * POST-based Server-Sent Events stream reader for `/api/v1/recipes/generate`.
 */
export async function streamRecipeGeneration(
  prompt: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch("/api/v1/recipes/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ prompt }),
    signal,
  });

  if (!response.ok || !response.body) {
    throw new Error(`Generation stream failed with HTTP ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";

      for (const frame of frames) {
        const dataLine = frame
          .split("\n")
          .find((line) => line.startsWith("data:"));
        if (!dataLine) continue;
        const rawJson = dataLine.slice(5).trim();
        if (!rawJson) continue;
        const parsed = JSON.parse(rawJson) as SSEEnvelope;
        callbacks.onEvent(parsed);
      }
    }
    callbacks.onComplete?.();
  } catch (err) {
    callbacks.onError?.(err instanceof Error ? err : new Error(String(err)));
  }
}
