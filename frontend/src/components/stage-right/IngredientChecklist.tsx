import type { IngredientGroupType, IngredientItem } from "../../types/recipe";

export interface IngredientChecklistProps {
  ingredients: IngredientItem[];
  checkedIds: Record<string, boolean>;
  onToggleIngredient: (id: string) => void;
}

const GROUP_LABELS: Record<IngredientGroupType, string> = {
  main: "主料",
  side: "配料",
  sauce: "调味料汁",
};

export function IngredientChecklist({
  ingredients,
  checkedIds,
  onToggleIngredient,
}: IngredientChecklistProps) {
  if (ingredients.length === 0) return null;

  const checkedCount = ingredients.filter((item) => checkedIds[item.id]).length;
  const groups: IngredientGroupType[] = ["main", "side", "sauce"];

  return (
    <section className="rounded-stage border border-ink-line bg-paper-deep/50 p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="font-serif-cn font-bold text-xl text-ink">备料手账清单</h3>
        <span className="text-xs text-ink-soft tabular-nums">
          已备 {checkedCount} / {ingredients.length}
        </span>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {groups.map((group) => {
          const groupItems = ingredients.filter((i) => i.group === group);
          return (
            <div key={group} className="space-y-2">
              <h4 className="text-xs font-semibold text-ink-soft border-b border-ink-line pb-1.5">
                {GROUP_LABELS[group]}
              </h4>
              <div className="space-y-1">
                {groupItems.map((item) => {
                  const checked = Boolean(checkedIds[item.id]);
                  return (
                    <button
                      key={item.id}
                      type="button"
                      role="checkbox"
                      aria-checked={checked}
                      onClick={() => onToggleIngredient(item.id)}
                      className="w-full min-h-[44px] px-3 rounded-xl flex items-center justify-between text-sm hover:bg-paper transition-colors"
                    >
                      <span className={checked ? "line-through opacity-55" : "text-ink"}>
                        {item.name}
                      </span>
                      <span className="text-xs text-ink-soft tabular-nums">{item.amount}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
