import { useCallback, useEffect } from "react";

import { stripBase, withBase } from "../services/basePath";

const RECIPE_ROUTE_PATTERN = /^\/recipes\/([A-Za-z0-9_-]+)\/?$/;

export function parseRecipeIdFromPathname(pathname: string): string | null {
  const match = RECIPE_ROUTE_PATTERN.exec(stripBase(pathname));
  return match ? match[1] : null;
}

export function buildRecipePathname(recipeId: string): string {
  return withBase(`/recipes/${encodeURIComponent(recipeId)}`);
}

/**
 * Synchronize studio active recipe with `/recipes/:id` browser History API routes.
 */
export function useRecipeRouter(onPopStateRecipeId: (recipeId: string | null) => void) {
  useEffect(() => {
    const handlePopState = () => {
      onPopStateRecipeId(parseRecipeIdFromPathname(window.location.pathname));
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, [onPopStateRecipeId]);

  const pushRecipeRoute = useCallback((recipeId: string, replace = false) => {
    const targetPath = buildRecipePathname(recipeId);
    if (window.location.pathname === targetPath) return;
    if (replace) {
      window.history.replaceState({ recipeId }, "", targetPath);
    } else {
      window.history.pushState({ recipeId }, "", targetPath);
    }
  }, []);

  return { pushRecipeRoute };
}
