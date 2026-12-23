import type { RecipeSummary } from "../../types/recipe";

export interface RecipeHistoryDrawerProps {
  items: RecipeSummary[];
  activeRecipeId?: string;
  onSelectRecipe: (recipeId: string) => void;
}

export function RecipeHistoryDrawer({
  items,
  activeRecipeId,
  onSelectRecipe,
}: RecipeHistoryDrawerProps) {
  return (
    <section className="p-4 border-t border-ink-line space-y-2" aria-label="历史与预置菜谱">
      <h3 className="text-xs font-semibold text-ink-soft">预置示例与历史记录</h3>
      {items.length === 0 ? (
        <p className="text-xs text-ink-soft/80">暂无已保存菜谱</p>
      ) : (
        <div className="space-y-1.5 max-h-36 overflow-y-auto">
          {items.map((item) => (
            <button
              key={item.recipeId}
              type="button"
              onClick={() => onSelectRecipe(item.recipeId)}
              className={`w-full text-left px-3 py-2 rounded-btn text-xs border transition-colors flex items-center justify-between ${
                item.recipeId === activeRecipeId
                  ? "border-vermilion bg-paper-deep font-medium"
                  : "border-ink-line bg-paper hover:bg-paper-deep"
              }`}
            >
              <span>{item.title}</span>
              <span className="text-ink-soft">{item.stepCount} 步</span>
            </button>
          ))}
        </div>
      )}
    </section>
  );
}
