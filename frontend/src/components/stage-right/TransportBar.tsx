import type { PlaybackSpeed, StepInteractionPhase } from "../../types/timeline";

export interface TransportBarProps {
  phase: StepInteractionPhase;
  speed: PlaybackSpeed;
  durationLabel: string;
  onPrimaryAction: () => void;
  onPrevStep: () => void;
  onNextStep: () => void;
  onReplay: () => void;
  onChangeSpeed: (speed: PlaybackSpeed) => void;
}

const SPEEDS: PlaybackSpeed[] = [0.75, 1, 1.5];

export function TransportBar({
  phase,
  speed,
  durationLabel,
  onPrimaryAction,
  onPrevStep,
  onNextStep,
  onReplay,
  onChangeSpeed,
}: TransportBarProps) {
  const primaryLabel =
    phase === "playing" ? "暂停" : phase === "completed" ? "下一步" : "触发动作";

  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-card border border-ink-line bg-paper-deep/60 px-4 py-3">
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={onPrimaryAction}
          aria-label={primaryLabel}
          className="h-11 px-5 rounded-btn bg-vermilion hover:bg-vermilion-deep text-cream text-sm font-medium transition-colors"
        >
          {primaryLabel}
        </button>
        <button
          type="button"
          onClick={onPrevStep}
          aria-label="上一步"
          className="w-11 h-11 rounded-full border border-ink-line text-xs hover:bg-paper-deep"
        >
          上步
        </button>
        <button
          type="button"
          onClick={onNextStep}
          aria-label="下一步"
          className="w-11 h-11 rounded-full border border-ink-line text-xs hover:bg-paper-deep"
        >
          下步
        </button>
        <button
          type="button"
          onClick={onReplay}
          aria-label="重播当前步骤"
          className="w-11 h-11 rounded-full border border-ink-line text-xs hover:bg-paper-deep"
        >
          重播
        </button>
      </div>

      <div className="flex items-center gap-3">
        <span className="text-xs text-ink-soft tabular-nums">{durationLabel}</span>
        <div className="inline-flex rounded-btn border border-ink-line overflow-hidden">
          {SPEEDS.map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => onChangeSpeed(option)}
              className={`h-9 px-3 text-xs tabular-nums transition-colors ${
                speed === option
                  ? "bg-vermilion text-cream font-medium"
                  : "bg-paper text-ink-soft hover:bg-paper-deep"
              }`}
            >
              {option}x
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
