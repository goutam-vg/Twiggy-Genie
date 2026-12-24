import { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import type { ToolTraceRecord } from "../../types/api";
import { describeToolStart, sanitizeActivitySummary } from "../../utils/format";

export function GenieActivity({
  traces,
  isLive = false,
  defaultExpanded = false,
}: {
  traces: ToolTraceRecord[];
  isLive?: boolean;
  defaultExpanded?: boolean;
}) {
  const [expanded, setExpanded] = useState(defaultExpanded || isLive);

  if (traces.length === 0) return null;

  const failedCount = traces.filter((t) => t.status === "failed" || t.status === "blocked").length;

  return (
    <div
      data-testid="tool-trace-panel"
      className="mt-2 rounded-2xl border border-stone-200/80 bg-[#FFFDFB] text-xs shadow-2xs"
    >
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between gap-2 px-3.5 py-2 text-left font-medium text-[#555555] hover:bg-[#FFF8F0]"
      >
        <span className="inline-flex items-center gap-1.5">
          {isLive ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-[#F47745]" />
          ) : (
            <Sparkles className="h-3.5 w-3.5 text-[#F47745]" />
          )}
          <span>
            {isLive
              ? "Working on your request..."
              : `Completed ${traces.length} step${traces.length === 1 ? "" : "s"}`}
          </span>
          {failedCount > 0 && (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
              Needs attention
            </span>
          )}
        </span>
        {expanded ? (
          <ChevronDown className="h-3.5 w-3.5 text-stone-400" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 text-stone-400" />
        )}
      </button>

      {expanded && (
        <ul className="space-y-2 border-t border-stone-100 px-3.5 py-2.5">
          {traces.map((t) => {
            const label = describeToolStart(t.tool_name, t.arguments || {});
            const cleanSummary = sanitizeActivitySummary(t.result_summary, t.tool_name);
            return (
              <li key={t.id} className="flex items-start gap-2">
                {t.status === "running" ? (
                  <Loader2 className="mt-0.5 h-3.5 w-3.5 shrink-0 animate-spin text-[#F47745]" />
                ) : t.status === "completed" ? (
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
                ) : t.status === "blocked" ? (
                  <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                ) : (
                  <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-500" />
                )}

                <div className="min-w-0 flex-1">
                  <p className="font-medium text-[#252525]">{label}</p>
                  {cleanSummary && t.status === "completed" && cleanSummary !== label && (
                    <p className="text-[11px] text-emerald-700">{cleanSummary}</p>
                  )}
                  {t.error && (
                    <p className="text-[11px] text-amber-800">
                      {t.error.toLowerCase().includes("allergen")
                        ? "Protected your allergy preferences."
                        : "Could not complete that step cleanly."}
                    </p>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
