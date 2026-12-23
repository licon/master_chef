import type { ReactNode } from "react";

export interface StudioSplitLayoutProps {
  recipeTitle?: string;
  isSidebarCollapsed: boolean;
  onToggleSidebar: () => void;
  leftPane: ReactNode;
  rightPane: ReactNode;
}

export function StudioSplitLayout({
  recipeTitle,
  isSidebarCollapsed,
  onToggleSidebar,
  leftPane,
  rightPane,
}: StudioSplitLayoutProps) {
  return (
    <div className="min-h-screen flex flex-col bg-paper text-ink">
      <header className="h-14 px-6 border-b border-ink-line bg-studio-bg flex items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center justify-center w-7 h-7 rounded-md bg-vermilion text-cream font-serif-cn font-black text-sm">
            厨
          </span>
          <span className="font-serif-cn font-bold text-lg tracking-tight">
            Master Chef AI
          </span>
          {recipeTitle ? (
            <span className="text-sm text-ink-soft border-l border-ink-line pl-3">
              {recipeTitle}
            </span>
          ) : null}
        </div>
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={isSidebarCollapsed ? "展开 AI 工坊侧栏" : "收起 AI 工坊侧栏"}
          className="px-3 py-1.5 rounded-btn border border-ink-line text-xs text-ink-soft hover:bg-paper-deep transition-colors"
        >
          {isSidebarCollapsed ? "展开 AI 工坊" : "专注灶台模式"}
        </button>
      </header>

      <div className="flex-1 flex overflow-hidden">
        {!isSidebarCollapsed ? (
          <aside className="w-[380px] shrink-0 border-r border-ink-line bg-studio-bg flex flex-col">
            {leftPane}
          </aside>
        ) : null}
        <main className="flex-1 overflow-y-auto p-6 lg:p-8">{rightPane}</main>
      </div>
    </div>
  );
}
