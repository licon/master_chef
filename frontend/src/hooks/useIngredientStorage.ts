const STORAGE_KEY_PREFIX = "master_chef:checked_ingredients:";

export function loadCheckedIngredients(recipeId: string): Record<string, boolean> {
  if (!recipeId) return {};
  try {
    const raw = window.localStorage.getItem(`${STORAGE_KEY_PREFIX}${recipeId}`);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as unknown;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const clean: Record<string, boolean> = {};
      for (const [key, val] of Object.entries(parsed as Record<string, unknown>)) {
        if (val === true) {
          clean[key] = true;
        }
      }
      return clean;
    }
  } catch {
    // Gracefully degrade to in-memory state when localStorage is unavailable
  }
  return {};
}

export function saveCheckedIngredients(
  recipeId: string,
  checkedIds: Record<string, boolean>,
): void {
  if (!recipeId) return;
  try {
    window.localStorage.setItem(
      `${STORAGE_KEY_PREFIX}${recipeId}`,
      JSON.stringify(checkedIds),
    );
  } catch {
    // Ignore storage quota or private-mode exceptions
  }
}
