"use client";

import { useEffect, useRef, useState } from "react";
import type { AgentEnvelope, AgentInterpretation, AgentSnapshot, WorkbenchRun } from "@/lib/types";
import { SHADOW } from "@/lib/ui";
import { howRead, listHead, progress, resultCount, shownText, youChose } from "@/lib/agent";
import { Pill } from "@/components/ui/Pill";
import { useWorkbench } from "@/components/workbench/WorkbenchContext";
import { ClarifyCard } from "./ClarifyCard";
import { Markdown } from "./Markdown";

/** Lines of an answer shown before the rest is folded away; nothing is ever dropped. */
const SHOWN_LINES = 40;

const LINK_BUTTON =
  "min-h-[32px] max-sm:min-h-[44px] rounded-md border-0 bg-transparent px-2.5 font-mono text-[12px] text-primary transition-colors " +
  "hover:text-text disabled:cursor-not-allowed disabled:opacity-50";

function AnswerText({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const lines = text.split("\n");
  const hidden = lines.length - SHOWN_LINES;
  const folded = hidden > 5 && !open;
  return (
    <div className="break-words text-sm leading-[1.62] text-text-soft">
      <Markdown text={folded ? lines.slice(0, SHOWN_LINES).join("\n") : text} />
      {hidden > 5 ? (
        <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} className={`${LINK_BUTTON} -ml-2.5`}>
          {open ? "Show fewer" : `Show ${hidden} more lines`}
        </button>
      ) : null}
    </div>
  );
}

/** The lists of an answer about a shared name: each under its entry, and each folded on its own, so that a long one
 *  never hides the next. A list's own heading says how many it holds, so the entry's heading does not repeat it. */
function ListsApart({ text, labels }: { text: string; labels: string[] }) {
  return (
    <div className="flex flex-col gap-2.5">
      {text.split("\n\n").map((block, n) => {
        const head = listHead(block, labels);
        return head ? (
          <div key={n} className="mt-1.5">
            <h3 className="m-0 break-words text-sm font-normal leading-[1.62] text-text-soft">
              <span className="font-semibold text-text">{head.names}</span>
              {/nothing found/.test(head.count) ? head.count : ""}
            </h3>
            {head.rest.map((line) => (
              <p key={line} className="m-0 break-words text-[13px] leading-normal text-text-muted">
                {line}
              </p>
            ))}
          </div>
        ) : (
          <AnswerText key={n} text={block.replace(/^(Also part of the answer, .*): [^:]*\.$/, "$1:")} />
        );
      })}
    </div>
  );
}

/** One entry's list instead of all of them. */
function OnlyOne({
  i,
  busy,
  onSwitch,
}: {
  i: AgentInterpretation;
  busy: boolean;
  onSwitch: (r: { id: string; label: string }) => void;
}) {
  return (
    <div role="group" aria-label={`Show one entry named ${i.name}`} className="flex flex-wrap gap-2">
      {i.others
        .filter((r) => r.total)
        .map((r) => (
          <button key={r.id} type="button" disabled={busy} onClick={() => onSwitch(r)} className={LINK_BUTTON} style={{ boxShadow: SHADOW.border }}>
            Only {r.id}
          </button>
        ))}
    </div>
  );
}

/** How a shared name was read, and a way to take another reading. */
function ReadingNote({
  i,
  said,
  busy,
  onSwitch,
}: {
  i: AgentInterpretation;
  /** The turn already says what the caller chose. */
  said: boolean;
  busy: boolean;
  onSwitch: (r: { id: string; label: string }) => void;
}) {
  const known = said && i.by === "caller";
  if (known && !(i.chosen && i.others.length)) return null;
  return (
    <div className="rounded-lg bg-[rgba(78,158,150,0.07)] px-3 py-2.5 text-[13px] leading-normal text-text-soft">
      <p className="m-0 break-words">
        {known ? `“${i.name}” is also the name of:` : howRead(i)}
        {!known && i.chosen && i.others.length ? " It is also the name of:" : ""}
      </p>
      {i.chosen && i.others.length ? (
        <ul className="m-0 mt-1 flex list-none flex-col gap-1 p-0">
          {i.others.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
              <span className="min-w-0 flex-[1_1_260px] break-words">
                <span className="text-text">{r.label}</span>
                {r.detail ? <span className="text-text-muted">: {r.detail}</span> : null}
              </span>
              {r.total ? (
                <button type="button" disabled={busy} onClick={() => onSwitch(r)} className={LINK_BUTTON} style={{ boxShadow: SHADOW.border }}>
                  Show {r.id} instead
                </button>
              ) : (
                <span className="text-text-muted">finds nothing</span>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function Result({
  env,
  said,
  busy,
  onSwitch,
}: {
  env: AgentEnvelope;
  said: boolean;
  busy: boolean;
  onSwitch: (r: { id: string; label: string }) => void;
}) {
  const labels = env.interpretations.flatMap((i) => [...(i.chosen ? [i.chosen] : []), ...i.others].map((r) => r.label));
  const text = env.answer ? shownText(env.answer.text, env.answer.sets) : "";
  return (
    <div className="flex flex-col gap-3">
      {env.answer ? (
        <>
          {labels.length ? <ListsApart text={text} labels={labels} /> : <AnswerText text={text} />}
          {env.status === "partial" ? (
            <p className="m-0 text-[13px] text-secondary">This list is not complete: a limit cut it short.</p>
          ) : null}
        </>
      ) : (
        <p className="m-0 break-words text-sm leading-[1.62] text-text-soft">
          {env.status === "error" ? "The run failed" : "No answer"}: {env.reason}
        </p>
      )}
      {env.alternatives.length ? (
        <ul className="m-0 flex list-none flex-col gap-1.5 p-0 text-[13px]">
          {env.alternatives.map((a) => (
            <li key={a.id ?? a.label} className="flex flex-wrap items-center justify-between gap-x-3">
              <span className="min-w-0 flex-[1_1_260px] break-words text-text-muted">
                <span className="text-text">{a.label}</span>, {resultCount(a.set.total)}
                {a.likelier ? ", more likely" : ""}
                {a.detail ? `: ${a.detail}` : ""}
              </span>
              {a.id ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onSwitch({ id: a.id as string, label: a.label })}
                  className={LINK_BUTTON}
                  style={{ boxShadow: SHADOW.border }}
                >
                  Show {a.id}
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      {env.interpretations.map((i) =>
        i.by !== "every" ? (
          <ReadingNote key={i.name} i={i} said={said} busy={busy} onSwitch={onSwitch} />
        ) : env.interpretations.length === 1 ? ( // with several names each list mixes them, so none stands alone
          <OnlyOne key={i.name} i={i} busy={busy} onSwitch={onSwitch} />
        ) : null,
      )}
    </div>
  );
}

/** What a screen reader is told when the turn's state changes. */
function announcement(a: AgentSnapshot): string {
  if (a.state === "waiting") return `Needs your answer. ${(a.clarification?.questions ?? []).map((q) => q.question).join(" ")}`;
  if (a.state === "done") return a.envelope?.answer ? "The answer is ready." : "The agent found no answer.";
  return "";
}

/** The reply of an agent turn: its question to you, its progress, or its answer and how it read a
 *  shared name. All of it comes from the run's own log, so it is the same after a reload. */
export function AgentReply({ run, live }: { run: WorkbenchRun; live: boolean }) {
  const { answerAgent, switchAgent, replaying } = useWorkbench();
  const a = run.agent as AgentSnapshot;
  const chose = useRef<HTMLParagraphElement>(null);
  const sent = useRef(false);
  const card = useRef<HTMLElement>(null);

  // A question that arrives below the fold would wait unseen.
  useEffect(() => {
    if (live && a.state === "waiting") card.current?.scrollIntoView({ block: "nearest" });
  }, [live, a.state]);

  // The form the keyboard was in is gone once its answer is recorded: go on from the line that replaces it.
  useEffect(() => {
    if (sent.current && a.told) {
      chose.current?.focus();
      sent.current = false;
    }
  }, [a.told]);

  return (
    <section
      ref={card}
      aria-label="Agent reply"
      className="flex w-full max-w-[92%] flex-col gap-3 rounded-[4px_13px_13px_13px] bg-surface px-[18px] py-4 max-sm:max-w-full max-sm:px-3"
      style={{ boxShadow: SHADOW.answerCard }}
    >
      <p role="status" className="sr-only">
        {announcement(a)}
      </p>
      <div>
        <Pill accent={a.state === "waiting" ? "amber" : "teal"} className="px-2 py-1 text-[11px]">
          {a.state === "waiting" ? "Needs your answer" : `Agent${a.graph ? ` · ${a.graph}` : ""}`}
        </Pill>
      </div>

      {a.told ? (
        <p ref={chose} tabIndex={-1} className="m-0 break-words text-[13px] text-text-muted">
          {youChose(a.told)}
        </p>
      ) : null}

      {a.state === "waiting" && a.clarification ? (
        <ClarifyCard
          clarification={a.clarification}
          busy={replaying}
          onAnswer={(answers) => {
            sent.current = true;
            answerAgent(run, answers);
          }}
        />
      ) : null}

      {a.state === "running" && live ? (
        <p className="m-0 flex items-center gap-2.5 text-sm text-text-muted">
          <span aria-hidden className="animate-pulse-dot h-2 w-2 rounded-full bg-primary" />
          {progress(a)}
        </p>
      ) : null}
      {a.state === "running" && !live && a.run_id ? (
        <div className="flex flex-wrap items-center justify-between gap-3 text-sm text-text-muted">
          <span>This answer is not finished. It may have been interrupted.</span>
          <button type="button" disabled={replaying} onClick={() => answerAgent(run)} className={LINK_BUTTON} style={{ boxShadow: SHADOW.border }}>
            Carry on
          </button>
        </div>
      ) : null}
      {a.state === "missing" ? (
        <p className="m-0 text-sm text-text-muted">The record of this run is no longer on this computer.</p>
      ) : null}

      {a.envelope ? <Result env={a.envelope} said={a.told !== null} busy={replaying} onSwitch={(r) => switchAgent(run, r)} /> : null}

      <p role="alert" className="m-0 break-words text-[13px] text-secondary empty:hidden">
        {run.agentError ?? ""}
      </p>
    </section>
  );
}
