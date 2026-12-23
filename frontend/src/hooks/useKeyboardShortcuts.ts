import { useEffect } from "react";

export interface KeyboardShortcutHandlers {
  onPrevStep: () => void;
  onNextStep: () => void;
  onSpaceAction: () => void;
  disabled?: boolean;
}

function isEditableElement(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
    return true;
  }
  return target.isContentEditable;
}

function isNativeInteractiveControl(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  if (tag === "BUTTON" || tag === "SUMMARY" || tag === "A") {
    return true;
  }
  const role = target.getAttribute("role");
  return role === "button" || role === "tab" || role === "checkbox";
}

/**
 * Global keyboard controller for Wok stage navigation (`<-` / `->` and `Space`).
 */
export function useKeyboardShortcuts({
  onPrevStep,
  onNextStep,
  onSpaceAction,
  disabled = false,
}: KeyboardShortcutHandlers): void {
  useEffect(() => {
    if (disabled) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.isComposing || event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }
      if (isEditableElement(event.target)) {
        return;
      }

      if (event.key === "ArrowLeft") {
        // Allow native tablist arrow navigation if focus is inside StepRail tabs
        if (event.target instanceof HTMLElement && event.target.getAttribute("role") === "tab") {
          return;
        }
        event.preventDefault();
        onPrevStep();
        return;
      }

      if (event.key === "ArrowRight") {
        if (event.target instanceof HTMLElement && event.target.getAttribute("role") === "tab") {
          return;
        }
        event.preventDefault();
        onNextStep();
        return;
      }

      if (event.code === "Space" || event.key === " ") {
        // Let native focused buttons/checkboxes handle Space themselves without double-firing
        if (isNativeInteractiveControl(event.target)) {
          return;
        }
        event.preventDefault();
        onSpaceAction();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onPrevStep, onNextStep, onSpaceAction, disabled]);
}
