import { withBase } from "./basePath";
import { getClientHeaders } from "./clientSession";
import type { RecipeManifest, RecipeSummary, StepAssetBundle } from "../types/recipe";

const API_BASE = withBase("/api/v1/recipes");

const svgMarkupCache = new Map<string, string>();
const inflightSvgRequests = new Map<string, Promise<string>>();

async function extractErrorDetail(response: Response, fallbackMessage: string): Promise<string> {
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data?.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
  } catch {
    // Ignore JSON parse failures on non-JSON error responses
  }
  return `${fallbackMessage} (HTTP ${response.status})`;
}

export function normalizeManifestStepAssets(manifest: RecipeManifest): RecipeManifest {
  const normalizedAssets: Record<number, StepAssetBundle> = {};
  for (const [key, bundle] of Object.entries(manifest.stepAssets ?? {})) {
    const numericKey = Number(key) || bundle.stepIndex;
    normalizedAssets[numericKey] = bundle;
  }
  return {
    ...manifest,
    stepAssets: normalizedAssets,
  };
}

export async function fetchRecipeSummaries(signal?: AbortSignal): Promise<RecipeSummary[]> {
  const response = await fetch(API_BASE, {
    headers: getClientHeaders(),
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, "获取历史菜谱列表失败"));
  }
  return (await response.json()) as RecipeSummary[];
}

export async function fetchRecipeManifest(
  recipeId: string,
  signal?: AbortSignal,
): Promise<RecipeManifest> {
  const response = await fetch(`${API_BASE}/${encodeURIComponent(recipeId)}`, {
    headers: getClientHeaders(),
    signal,
  });
  if (!response.ok) {
    throw new Error(await extractErrorDetail(response, `加载菜谱「${recipeId}」失败`));
  }
  const raw = (await response.json()) as RecipeManifest;
  return normalizeManifestStepAssets(raw);
}

export function invalidateSvgCache(svgUrl?: string): void {
  if (!svgUrl) {
    svgMarkupCache.clear();
    return;
  }
  svgMarkupCache.delete(svgUrl);
}

export async function fetchSvgMarkup(
  svgUrl: string,
  options?: { signal?: AbortSignal; bypassCache?: boolean },
): Promise<string> {
  const bypass = Boolean(options?.bypassCache);
  if (!bypass) {
    const cached = svgMarkupCache.get(svgUrl);
    if (cached !== undefined) {
      return cached;
    }
    if (!options?.signal) {
      const existing = inflightSvgRequests.get(svgUrl);
      if (existing) {
        return existing;
      }
    }
  }

  const requestPromise = (async () => {
    const response = await fetch(withBase(svgUrl), {
      signal: options?.signal,
      cache: bypass ? "no-cache" : "default",
    });
    if (!response.ok) {
      throw new Error(`加载矢量场景失败 (${response.status}): ${svgUrl}`);
    }
    const text = await response.text();
    svgMarkupCache.set(svgUrl, text);
    return text;
  })();

  if (!options?.signal && !bypass) {
    inflightSvgRequests.set(svgUrl, requestPromise);
  }

  try {
    return await requestPromise;
  } finally {
    inflightSvgRequests.delete(svgUrl);
  }
}
