import { Check } from "lucide-react";
import type { IngredientGroupType, IngredientItem } from "../../types/recipe";

export interface IngredientChecklistProps {
  ingredients: IngredientItem[];
  checkedIds: Record<string, boolean>;
  onToggleIngredient: (id: string) => void;
  onResetAll?: () => void;
}

const GROUP_LABELS: Record<IngredientGroupType, string> = {
  main: "主料",
  side: "配料 · 小料",
  sauce: "碗芡 · 调味料汁",
};

export function IngredientChecklist({
  ingredients,
  checkedIds,
  onToggleIngredient,
  onResetAll,
}: IngredientChecklistProps) {
  if (ingredients.length === 0) return null;

  const checkedCount = ingredients.filter((item) => checkedIds[item.id]).length;
  const allPrepared = checkedCount === ingredients.length;
  const groups: IngredientGroupType[] = ["main", "side", "sauce"];

  return (
    <section
      aria-label="备料手账清单"
      className="rounded-stage border border-ink-line bg-paper-deep/55 p-6 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <h3 className="font-serif-cn font-bold text-xl text-ink">备料手账清单</h3>
          <span
            className={`px-2.5 py-0.5 rounded-full text-xs font-medium tabular-nums border ${
              allPrepared
                ? "bg-jade/15 border-jade/40 text-jade"
                : "bg-paper border-ink-line text-ink-soft"
            }`}
          >
            已备 {checkedCount} / {ingredients.length}
          </span>
        </div>

        {checkedCount > 0 && onResetAll ? (
          <button
            type="button"
            onClick={onResetAll}
            aria-label="清空全部已勾选备料"
            className="text-xs text-ink-soft hover:text-vermilion transition-colors px-2 py-1 rounded"
          >
            重置勾选
          </button>
        ) : null}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {groups.map((group) => {
          const groupItems = ingredients.filter((i) => i.group === group);
          return (
            <div key={group} className="space-y-2">
              <div className="flex items-center justify-between border-b border-ink-line pb-1.5">
                <h4 className="text-xs font-semibold tracking-wider text-ink-soft">
                  {GROUP_LABELS[group]}
                </h4>
                <span className="text-[11px] text-ink-soft/80 tabular-nums">
                  {groupItems.length} 项
                </span>
              </div>

              {groupItems.length === 0 ? (
                <p className="text-xs text-ink-soft/70 py-2">本组无额外配料</p>
              ) : (
                <div className="space-y-1">
                  {groupItems.map((item) => {
                    const checked = Boolean(checkedIds[item.id]);
                    return (
                      <button
                        key={item.id}
                        type="button"
                        role="checkbox"
                        aria-checked={checked}
                        aria-label={`${item.name} ${item.amount}`}
                        onClick={() => onToggleIngredient(item.id)}
                        className="w-full min-h-[44px] px-3 py-1.5 rounded-xl flex items-center justify-between gap-2 text-left text-[14px] leading-[1.5] hover:bg-paper transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-chili-gold"
                      >
                        <span className="flex items-center gap-2.5 min-w-0">
                          <span
                            aria-hidden="true"
                            className={`w-5 h-5 shrink-0 rounded-[6px] border flex items-center justify-center transition-colors ${
                              checked
                                ? "bg-jade border-jade text-cream"
                                : "border-ink-line bg-paper"
                            }`}
                          >
                            {checked ? <Check className="w-3.5 h-3.5 stroke-[2.6]" /> : null}
                          </span>
                          <span
                            className={`truncate transition-opacity ${
                              checked ? "line-through opacity-55 text-ink-soft" : "text-ink"
                            }`}
                          >
                            {item.name}
                          </span>
                        </span>
                        <span
                          className={`text-xs shrink-0 tabular-nums ${
                            checked ? "opacity-50 text-ink-soft" : "text-ink-soft"
                          }`}
                        >
                          {item.amount}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
