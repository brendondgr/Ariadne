"use client";

import { motion } from "motion/react";
import type { WorkbenchRun } from "@/lib/types";
import { tabFade } from "@/lib/motion";
import { useWorkbench } from "@/components/workbench/WorkbenchContext";
import { ChevronRight } from "@/components/ui/icons";
import { InspectorTabs } from "./InspectorTabs";
import { ProgressMeter } from "./ProgressMeter";
import { RunController } from "./RunController";
import { TraceTab } from "./TraceTab";
import { EvidenceTab } from "./EvidenceTab";
import { JoinIndexTab } from "./JoinIndexTab";
import { RawJsonTab } from "./RawJsonTab";

/** The inspector's inner content (header, tabs, meter, tab body), shared by the
 *  desktop inline panel and the mobile slide-over drawer. */
export function InspectorContent({ run, onClose }: { run: WorkbenchRun; onClose: () => void }) {
  const { activeTab, runs, activeRunId } = useWorkbench();
  const turnIndex = runs.findIndex((r) => r.id === activeRunId);
  const turnLabel = turnIndex >= 0 ? `turn #${turnIndex + 1}` : "no turn";
  return (
    <div className="flex h-full min-h-0 w-full flex-col">
      <div className="flex-[0_0_auto] px-4 pt-[13px]">
        <div className="mb-[11px] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="font-mono text-[11px] uppercase tracking-[0.1em] text-text-muted">
              Inspector
            </span>
            <span className="text-[12px] text-[#c9c6bd]">— {turnLabel}</span>
          </div>
          <div className="flex items-center gap-1.5">
            {/* replays the pipeline's stages; an agent answer has none */}
            {!run.agent && <RunController />}
            <button
              type="button"
              onClick={onClose}
              title="Collapse inspector"
              aria-label="Collapse inspector"
              className="flex h-[26px] w-[26px] items-center justify-center rounded-md border-0 bg-transparent text-text-muted shadow-border hover:text-primary"
            >
              <ChevronRight />
            </button>
          </div>
        </div>
        {!run.agent && <InspectorTabs />}
      </div>

      {run.agent ? (
        // The tabs and the meter describe the pipeline, which did not run here.
        <p className="px-4 pt-1 text-[13px] leading-relaxed text-text-muted">
          The steps behind an agent answer aren’t shown here yet.
        </p>
      ) : (
        <>
          <ProgressMeter run={run} />

          <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-6 pt-3.5">
            {/* Remount + fade the active tab on switch. No exit animation / no
                AnimatePresence mode="wait" here: the trace tab's heavy nested-motion
                subtree never settled its exit, which stalled tab switching. */}
            <motion.div key={activeTab} variants={tabFade} initial="hidden" animate="show">
              {activeTab === "trace" && <TraceTab run={run} />}
              {activeTab === "evidence" && <EvidenceTab evidence={run.evidence} />}
              {activeTab === "join" && <JoinIndexTab candidates={run.joinIndex} joinKey={run.joinKey} />}
              {activeTab === "raw" && <RawJsonTab run={run} />}
            </motion.div>
          </div>
        </>
      )}
    </div>
  );
}
