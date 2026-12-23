import { useState, type FormEvent } from "react";

export interface PromptComposerProps {
  isGenerating: boolean;
  onSubmitPrompt: (prompt: string) => void;
}

const INSPIRATION_PROMPTS = [
  "做一道正宗川味宫保鸡丁",
  "新手零失败滑嫩番茄炒蛋",
  "蒜香黄油煎牛排配芦笋",
];

export function PromptComposer({ isGenerating, onSubmitPrompt }: PromptComposerProps) {
  const [input, setInput] = useState("");

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isGenerating) return;
    onSubmitPrompt(trimmed);
  };

  return (
    <form onSubmit={handleSubmit} className="p-4 border-b border-ink-line space-y-3">
      <label htmlFor="recipe-prompt" className="block text-xs font-medium text-ink-soft">
        一句话生成交互式烹饪动画
      </label>
      <textarea
        id="recipe-prompt"
        rows={3}
        value={input}
        onChange={(e) => setInput(e.target.value)}
        placeholder="例如：做一道小荔枝口川味宫保鸡丁..."
        disabled={isGenerating}
        className="w-full rounded-card border border-ink-line bg-paper px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-soft/60 focus:outline-none focus:ring-2 focus:ring-chili-gold resize-none"
      />
      <div className="flex flex-wrap gap-1.5">
        {INSPIRATION_PROMPTS.map((sample) => (
          <button
            key={sample}
            type="button"
            disabled={isGenerating}
            onClick={() => setInput(sample)}
            className="text-xs px-2.5 py-1 rounded-full border border-ink-line text-ink-soft hover:bg-paper-deep transition-colors"
          >
            {sample}
          </button>
        ))}
      </div>
      <button
        type="submit"
        disabled={isGenerating || input.trim().length < 2}
        className="w-full h-11 rounded-btn bg-vermilion hover:bg-vermilion-deep text-cream font-medium text-sm transition-colors disabled:opacity-50"
      >
        {isGenerating ? "主厨 Agent 编排绘图中..." : "生成交互式菜谱动画"}
      </button>
    </form>
  );
}
