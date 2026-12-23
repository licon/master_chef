import { useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Sparkles, Square } from "lucide-react";

export interface PromptComposerProps {
  isGenerating: boolean;
  onSubmitPrompt: (prompt: string) => void;
  onStopGeneration: () => void;
}

const INSPIRATION_PROMPTS = [
  "做一道正宗川味宫保鸡丁",
  "新手零失败滑嫩番茄炒蛋",
  "蒜香黄油煎牛排配芦笋",
  "川味麻婆豆腐紧汁亮油",
];

export function PromptComposer({
  isGenerating,
  onSubmitPrompt,
  onStopGeneration,
}: PromptComposerProps) {
  const [input, setInput] = useState("");
  const textareaId = useId();
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const submitTrimmed = () => {
    const trimmed = input.trim();
    if (trimmed.length < 2 || isGenerating) return;
    onSubmitPrompt(trimmed);
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    submitTrimmed();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submitTrimmed();
    }
  };

  return (
    <form onSubmit={handleSubmit} className="p-4 border-b border-ink-line space-y-3 shrink-0">
      <div className="flex items-center justify-between">
        <label htmlFor={textareaId} className="block text-xs font-semibold text-ink">
          一句话生成交互式烹饪动画
        </label>
        <span className="text-[11px] text-ink-soft">Enter 发送 · Shift+Enter 换行</span>
      </div>

      <textarea
        ref={textareaRef}
        id={textareaId}
        rows={3}
        maxLength={300}
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="例如：教我做一道滑嫩不老的番茄炒蛋，或者还原传统川味鱼香肉丝..."
        disabled={isGenerating}
        className="w-full rounded-card border border-ink-line bg-paper px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-soft/60 focus:outline-none focus:ring-2 focus:ring-chili-gold resize-none disabled:opacity-60"
      />

      <div className="flex flex-wrap gap-1.5" aria-label="灵感示例词">
        {INSPIRATION_PROMPTS.map((sample) => (
          <button
            key={sample}
            type="button"
            disabled={isGenerating}
            onClick={() => {
              setInput(sample);
              textareaRef.current?.focus();
            }}
            className="text-xs px-2.5 py-1 rounded-full border border-ink-line bg-paper/75 text-ink-soft hover:text-ink hover:bg-paper-deep transition-colors disabled:opacity-50"
          >
            {sample}
          </button>
        ))}
      </div>

      {isGenerating ? (
        <div className="flex items-center gap-2">
          <div className="flex-1 h-11 px-3.5 rounded-btn bg-paper-deep border border-ink-line text-ink text-xs font-medium inline-flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-chili-gold animate-pulse shrink-0" />
            <span className="truncate">主厨 Agent 并行沙箱绘图中...</span>
          </div>
          <button
            type="button"
            onClick={onStopGeneration}
            aria-label="停止当前生成任务"
            className="h-11 px-3.5 rounded-btn border border-vermilion text-vermilion hover:bg-vermilion/10 text-xs font-medium inline-flex items-center gap-1.5 transition-colors shrink-0"
          >
            <Square className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
            <span>停止</span>
          </button>
        </div>
      ) : (
        <button
          type="submit"
          disabled={input.trim().length < 2}
          className="w-full h-11 rounded-btn bg-vermilion hover:bg-vermilion-deep text-cream font-medium text-sm inline-flex items-center justify-center gap-2 transition-colors focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-chili-gold disabled:opacity-50 disabled:pointer-events-none"
        >
          <Sparkles className="w-4 h-4" aria-hidden="true" />
          <span>生成交互式菜谱动画</span>
        </button>
      )}
    </form>
  );
}
