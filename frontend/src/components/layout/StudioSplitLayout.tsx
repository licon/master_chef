import { useState, type ReactNode } from "react";
import { buildRecipePathname } from "../../hooks/useRecipeRouter";
import { AnimatePresence, motion } from "framer-motion";
import {
  Check,
  Flame,
  PanelLeftClose,
  PanelLeftOpen,
  Share2,
  Sparkles,
  X,
} from "lucide-react";
import type { MobileStudioTab } from "../../store/studioStore";

export interface StudioSplitLayoutProps {
  recipeId?: string;
  recipeTitle?: string;
  isGenerating: boolean;
  readyStepCount: number;
  totalStepCount: number;
  isSidebarCollapsed: boolean;
  isMobileDrawerOpen: boolean;
  mobileTab: MobileStudioTab;
  onToggleSidebar: () => void;
  onSetMobileDrawer: (open: boolean) => void;
  onChangeMobileTab: (tab: MobileStudioTab) => void;
  leftPane: ReactNode;
  rightPane: ReactNode;
}

export function StudioSplitLayout({
  recipeId,
  recipeTitle,
  isGenerating,
  readyStepCount,
  totalStepCount,
  isSidebarCollapsed,
  isMobileDrawerOpen,
  mobileTab,
  onToggleSidebar,
  onSetMobileDrawer,
  onChangeMobileTab,
  leftPane,
  rightPane,
}: StudioSplitLayoutProps) {
  const [copiedLink, setCopiedLink] = useState(false);

  const canShareRecipe = Boolean(recipeId && totalStepCount > 0 && !isGenerating);
  const shareTargetName = recipeTitle?.trim() || "这道菜";

  const handleCopyShareLink = async () => {
    if (!recipeId || !canShareRecipe) return;
    const shareUrl = `${window.location.origin}${buildRecipePathname(recipeId)}`;
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopiedLink(true);
      window.setTimeout(() => setCopiedLink(false), 2000);
    } catch {
      // Fallback: update URL bar so user can copy manually
      window.history.replaceState({ recipeId }, "", buildRecipePathname(recipeId));
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-paper text-ink">
      {/* Global TopBar */}
      <header className="sticky top-0 z-30 h-14 px-4 sm:px-6 border-b border-ink-line bg-studio-bg flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          <span
            aria-hidden="true"
            className="inline-flex items-center justify-center w-7 h-7 shrink-0 rounded-md bg-vermilion text-cream font-serif-cn font-black text-sm"
          >
            厨
          </span>
          <span className="font-serif-cn font-bold text-base sm:text-lg tracking-tight shrink-0">
            Master Chef AI
          </span>

          {recipeTitle ? (
            <span className="hidden sm:inline-block text-sm text-ink-soft border-l border-ink-line pl-3 truncate max-w-[240px] lg:max-w-[340px]">
              {recipeTitle}
            </span>
          ) : null}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {isGenerating ? (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-chili-gold/15 border border-chili-gold/45 text-xs text-ink font-medium tabular-nums">
              <span className="w-2 h-2 rounded-full bg-chili-gold animate-pulse" />
              <span>
                制作中 {totalStepCount > 0 ? `${readyStepCount}/${totalStepCount}` : ""}
              </span>
            </span>
          ) : null}

          {canShareRecipe ? (
            <button
              type="button"
              onClick={handleCopyShareLink}
              aria-label={`分享「${shareTargetName}」烹饪教程`}
              title={`复制「${shareTargetName}」的专属烹饪手账链接`}
              className="inline-flex items-center gap-1.5 h-9 px-3 rounded-btn border border-ink-line bg-paper hover:bg-paper-deep text-xs text-ink transition-colors shrink-0 max-w-[180px] sm:max-w-[230px]"
            >
              {copiedLink ? (
                <>
                  <Check className="w-3.5 h-3.5 text-jade shrink-0" aria-hidden="true" />
                  <span className="text-jade font-medium truncate">
                    已复制「{shareTargetName}」链接
                  </span>
                </>
              ) : (
                <>
                  <Share2 className="w-3.5 h-3.5 text-vermilion shrink-0" aria-hidden="true" />
                  <span className="hidden sm:inline truncate">分享这道菜</span>
                  <span className="sm:hidden">分享本菜</span>
                </>
              )}
            </button>
          ) : null}

          {/* Tablet (768px ~ 1279px) Slide-Over Drawer Trigger */}
          <button
            type="button"
            onClick={() => onSetMobileDrawer(!isMobileDrawerOpen)}
            aria-label={isMobileDrawerOpen ? "关闭 AI 工坊抽屉" : "打开 AI 工坊抽屉"}
            className="hidden md:inline-flex xl:hidden items-center gap-1.5 h-9 px-3 rounded-btn border border-ink-line bg-paper text-xs text-ink hover:bg-paper-deep transition-colors"
          >
            <PanelLeftOpen className="w-3.5 h-3.5 text-vermilion" aria-hidden="true" />
            <span>AI 工坊</span>
          </button>

          {/* Desktop (>= 1280px) Sidebar Collapse Toggle */}
          <button
            type="button"
            onClick={onToggleSidebar}
            aria-label={isSidebarCollapsed ? "展开 AI 工坊侧栏" : "收起 AI 工坊侧栏进入专注灶台模式"}
            className="hidden xl:inline-flex items-center gap-1.5 h-9 px-3 rounded-btn border border-ink-line bg-paper text-xs text-ink-soft hover:text-ink hover:bg-paper-deep transition-colors"
          >
            {isSidebarCollapsed ? (
              <>
                <PanelLeftOpen className="w-3.5 h-3.5 text-vermilion" aria-hidden="true" />
                <span>展开 AI 工坊</span>
              </>
            ) : (
              <>
                <PanelLeftClose className="w-3.5 h-3.5" aria-hidden="true" />
                <span>专注灶台模式</span>
              </>
            )}
          </button>
        </div>
      </header>

      {/* Mobile (< 768px) Dual Tab Switcher */}
      <nav
        aria-label="移动端视图切换"
        className="md:hidden sticky top-14 z-20 grid grid-cols-2 border-b border-ink-line bg-studio-bg px-2 pt-1.5 gap-2"
      >
        <button
          type="button"
          onClick={() => onChangeMobileTab("stage")}
          aria-current={mobileTab === "stage" ? "page" : undefined}
          className={`min-h-[44px] rounded-t-xl border-b-2 text-xs font-medium inline-flex items-center justify-center gap-1.5 transition-colors ${
            mobileTab === "stage"
              ? "border-vermilion text-vermilion bg-paper/70 font-semibold"
              : "border-transparent text-ink-soft"
          }`}
        >
          <Flame className="w-3.5 h-3.5" aria-hidden="true" />
          <span>灶台动画</span>
        </button>

        <button
          type="button"
          onClick={() => onChangeMobileTab("studio")}
          aria-current={mobileTab === "studio" ? "page" : undefined}
          className={`min-h-[44px] rounded-t-xl border-b-2 text-xs font-medium inline-flex items-center justify-center gap-1.5 transition-colors ${
            mobileTab === "studio"
              ? "border-vermilion text-vermilion bg-paper/70 font-semibold"
              : "border-transparent text-ink-soft"
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
          <span>菜谱工坊</span>
          {isGenerating && totalStepCount > 0 ? (
            <span className="px-1.5 py-0.2 rounded-full bg-chili-gold/20 text-[10px] text-ink tabular-nums">
              {readyStepCount}/{totalStepCount}
            </span>
          ) : null}
        </button>
      </nav>

      {/* Body Container */}
      <div className="flex-1 flex relative">
        {/* 1. Desktop (>= 1280px) Persistent Collapsible Left Sidebar */}
        {!isSidebarCollapsed ? (
          <aside
            aria-label="AI 主厨工坊侧栏"
            className="hidden xl:flex w-[390px] shrink-0 border-r border-ink-line bg-studio-bg flex-col h-[calc(100vh-3.5rem)] sticky top-14"
          >
            {leftPane}
          </aside>
        ) : null}

        {/* 2. Tablet (768px ~ 1279px) Slide-Over Left Drawer */}
        <AnimatePresence>
          {isMobileDrawerOpen ? (
            <div className="hidden md:block xl:hidden fixed inset-0 z-40">
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.2 }}
                onClick={() => onSetMobileDrawer(false)}
                className="absolute inset-0 bg-ink/45"
                aria-hidden="true"
              />
              <motion.aside
                initial={{ x: "-100%" }}
                animate={{ x: 0 }}
                exit={{ x: "-100%" }}
                transition={{ duration: 0.26, ease: [0.2, 0.7, 0.2, 1] }}
                aria-label="AI 主厨工坊抽屉"
                className="relative w-[390px] max-w-[86vw] h-full bg-studio-bg border-r border-ink-line flex flex-col shadow-2xl"
              >
                <div className="h-12 px-4 border-b border-ink-line flex items-center justify-between shrink-0">
                  <span className="font-serif-cn font-bold text-sm text-ink">
                    AI 主厨工坊
                  </span>
                  <button
                    type="button"
                    onClick={() => onSetMobileDrawer(false)}
                    aria-label="关闭抽屉"
                    className="w-10 h-10 rounded-full hover:bg-paper-deep inline-flex items-center justify-center text-ink-soft"
                  >
                    <X className="w-4 h-4" aria-hidden="true" />
                  </button>
                </div>
                <div className="flex-1 min-h-0 flex flex-col">{leftPane}</div>
              </motion.aside>
            </div>
          ) : null}
        </AnimatePresence>

        {/* 3. Mobile (< 768px) Studio Tab Content */}
        {mobileTab === "studio" ? (
          <section
            aria-label="移动端 AI 主厨工坊"
            className="md:hidden flex-1 flex flex-col bg-studio-bg min-h-[calc(100vh-6.5rem)]"
          >
            {leftPane}
          </section>
        ) : null}

        {/* 4. Right Interactive Wok Stage & Hand-Journal Preview */}
        <main
          className={`flex-1 min-w-0 p-4 sm:p-6 lg:p-8 ${
            mobileTab === "stage" ? "block" : "hidden md:block"
          }`}
        >
          {rightPane}
        </main>
      </div>
    </div>
  );
}
