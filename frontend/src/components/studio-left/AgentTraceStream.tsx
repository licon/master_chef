import type { StepSandboxTrace } from "../../types/agent-events";

export interface AgentTraceStreamProps {
  traces: StepSandboxTrace[];
}

export function AgentTraceStream({ traces }: AgentTraceStreamProps) {
  return (
    <section className="flex-1 overflow-y-auto p-4 space-y-3" aria-label="LangGraph 执行轨迹">
      <div className="flex items-center justify-between">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-ink-soft">
          LangGraph & Python 沙箱轨迹
        </h2>
      </div>
      {traces.length === 0 ? (
        <p className="text-xs text-ink-soft leading-relaxed">
          输入一句话菜谱后，此处将实时展示菜谱规划、共享视觉资产字典以及分步并行 Python
          矢量绘图沙箱代码与校验状态。
        </p>
      ) : (
        <ul className="space-y-2">
          {traces.map((trace) => (
            <li
              key={trace.stepIndex}
              className="rounded-card border border-ink-line bg-paper p-3 text-xs space-y-1.5"
            >
              <div className="flex items-center justify-between font-medium">
                <span>Step {String(trace.stepIndex).padStart(2, "0")} 沙箱任务</span>
                <span className="text-ink-soft">{trace.status}</span>
              </div>
              {trace.pythonCode ? (
                <details className="pt-1">
                  <summary className="cursor-pointer text-ink-soft hover:text-ink">
                    查看生成的 Python drawsvg 脚本
                  </summary>
                  <pre className="mt-2 p-2.5 rounded-lg bg-ink text-cream font-mono text-[11px] overflow-x-auto">
                    {trace.pythonCode}
                  </pre>
                </details>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
