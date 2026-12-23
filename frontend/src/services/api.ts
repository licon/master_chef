import type { RecipeManifest, RecipeSummary } from "../types/recipe";

const API_BASE = "/api/v1/recipes";

export async function fetchRecipeSummaries(): Promise<RecipeSummary[]> {
  const response = await fetch(API_BASE);
  if (!response.ok) {
    throw new Error(`Failed to fetch recipe summaries: ${response.status}`);
  }
  return (await response.json()) as RecipeSummary[];
}

export async function fetchRecipeManifest(recipeId: string): Promise<RecipeManifest> {
  const response = await fetch(`${API_BASE}/${encodeURIComponent(recipeId)}`);
  if (!response.ok) {
    throw new Error(`Failed to fetch recipe manifest '${recipeId}': ${response.status}`);
  }
  return (await response.json()) as RecipeManifest;
}
