import { useState } from "react";
import { BookOpen, ChevronDown, ChevronUp } from "lucide-react";
import type { RecipeBuildStatus, RecipeSummary } from "../../types/recipe";

export interface RecipeHistoryDrawerProps {
  items: RecipeSummary[];
  activeRecipeId?: string;
  isLoading?: boolean;
  onSelectRecipe: (recipeId: string) => void;
}

const STATUS_DOT: Record<RecipeBuildStatus, string> = {
  completed: "bg-jade",
  partial_completed: "bg-chili-gold",
  generating: "bg-chili-gold animate-pulse",
  failed: "bg-vermilion",
};

export function RecipeHistoryDrawer({
  items,
  activeRecipeId,
  isLoading = false,
  onSelectRecipe,
}: RecipeHistoryDrawerProps) {
  const [isExpanded, setIsExpanded] = useState(true);

  return (
    <section
      className="border-t border-ink-line bg-studio-bg shrink-0"
      aria-label="预置示例与本地历史菜谱"
    >
      <button
        type="button"
        onClick={() => setIsExpanded((prev) => !prev)}
        aria-expanded={isExpanded}
        className="w-full px-4 py-3 flex items-center justify-between text-xs font-semibold text-ink-soft hover:text-ink hover:bg-paper-deep/40 transition-colors"
      >
        <span className="inline-flex items-center gap-1.5">
          <BookOpen className="w-3.5 h-3.5 text-vermilion" aria-hidden="true" />
          <span>预置标杆与历史手账 ({items.length})</span>
        </span>
        {isExpanded ? (
          <ChevronDown className="w-4 h-4" aria-hidden="true" />
        ) : (
          <ChevronUp className="w-4 h-4" aria-hidden="true" />
        )}
      </button>

      {isExpanded ? (
        <div className="px-4 pb-4">
          {items.length === 0 ? (
            <p className="text-xs text-ink-soft/80 py-1">
              {isLoading ? "正在读取本地菜谱手账..." : "暂无已保存菜谱"}
            </p>
          ) : (
            <div className="space-y-1.5 max-h-44 overflow-y-auto pr-0.5">
              {items.map((item) => {
                const isActive = item.recipeId === activeRecipeId;
                const dotClass = STATUS_DOT[item.status] ?? "bg-ink-line";

                return (
                  <button
                    key={item.recipeId}
                    type="button"
                    onClick={() => onSelectRecipe(item.recipeId)}
                    aria-current={isActive ? "true" : undefined}
                    className={`w-full min-h-[44px] text-left px-3 py-2 rounded-btn text-xs border transition-colors flex items-center justify-between gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold ${
                      isActive
                        ? "border-vermilion bg-paper-deep font-medium"
                        : "border-ink-line bg-paper hover:bg-paper-deep/80"
                    }`}
                  >
                    <div className="min-w-0 flex items-center gap-2">
                      <span
                        className={`w-2 h-2 rounded-full shrink-0 ${dotClass}`}
                        aria-hidden="true"
                      />
                      <span className="truncate text-ink">{item.title}</span>
                      {item.isPreset ? (
                        <span className="px-1.5 py-0.2 rounded bg-vermilion text-cream text-[10px] font-serif-cn font-bold shrink-0">
                          标杆
                        </span>
                      ) : null}
                    </div>
                    <span className="text-ink-soft shrink-0 tabular-nums">
                      {item.stepCount} 步
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      ) : null}
    </section>
  );
}
