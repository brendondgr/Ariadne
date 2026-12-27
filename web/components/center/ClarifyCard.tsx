"use client";

import { useId, useState, type FormEvent } from "react";
import type { AgentAnswer, AgentQuestion, AgentSnapshot } from "@/lib/types";
import { kindWords, resultCount } from "@/lib/agent";

/** What is picked for one question: an option's position, every entry, or the caller's own words. */
type Pick = { on: number | "all" | "text" | null; text: string };

const ROW =
  "flex min-h-[44px] cursor-pointer gap-3 rounded-lg px-3 py-2.5 transition-colors " +
  "hover:bg-[rgba(235,230,220,0.03)] has-[:checked]:bg-[rgba(78,158,150,0.1)]";
const RADIO = "h-4 w-4 shrink-0 [color-scheme:dark] accent-[var(--color-primary)]";

/** The answer a pick stands for, or null while nothing usable is picked. */
export function toAnswer(position: number, q: AgentQuestion, pick: Pick): AgentAnswer | null {
  if (pick.on === "all") return { question: position, all: true };
  if (pick.on === "text") return pick.text.trim() ? { question: position, text: pick.text.trim() } : null;
  return pick.on === null ? null : { question: position, choice: q.options[pick.on].label };
}

function Question({
  q,
  pick,
  onPick,
  disabled,
}: {
  q: AgentQuestion;
  pick: Pick;
  onPick: (p: Pick) => void;
  disabled: boolean;
}) {
  const name = useId();
  return (
    <fieldset disabled={disabled} className="m-0 min-w-0 border-0 p-0">
      <legend className="mb-2 p-0 text-[15px] font-medium leading-snug text-text">{q.question}</legend>
      <div className="flex flex-col gap-1">
        {q.options.map((o, i) => (
          <label key={o.label} className={`${ROW} items-start`}>
            <input
              type="radio"
              name={name}
              className={`mt-[3px] ${RADIO}`}
              checked={pick.on === i}
              onChange={() => onPick({ ...pick, on: i })}
            />
            <span className="min-w-0 flex-1">
              <span className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
                <span className="text-sm font-medium text-text">{o.label}</span>
                {o.kind ? <span className="text-[13px] text-text-muted">{kindWords(o.kind)}</span> : null}
                {o.total !== null ? (
                  <span className="text-[13px] text-text-soft sm:ml-auto">{resultCount(o.total)}</span>
                ) : null}
              </span>
              {o.detail ? (
                <span className="mt-0.5 block break-words text-[13px] leading-normal text-text-muted">{o.detail}</span>
              ) : null}
            </span>
          </label>
        ))}
        {q.allow_all ? (
          <label className={`${ROW} items-center`}>
            <input
              type="radio"
              name={name}
              className={RADIO}
              checked={pick.on === "all"}
              onChange={() => onPick({ ...pick, on: "all" })}
            />
            <span className="text-sm text-text">All of them, listed separately</span>
          </label>
        ) : null}
        <div className={`${ROW} flex-wrap items-center`}>
          <label className="flex min-h-[24px] cursor-pointer items-center gap-3 text-sm text-text">
            <input
              type="radio"
              name={name}
              className={RADIO}
              checked={pick.on === "text"}
              onChange={() => onPick({ ...pick, on: "text" })}
            />
            Something else
          </label>
          <input
            type="text"
            value={pick.text}
            onChange={(e) => onPick({ on: "text", text: e.target.value })}
            aria-label={`Something else for "${q.header}": a name, an identifier or your own words`}
            placeholder="a name, an identifier or your own words"
            autoComplete="off"
            className="min-h-[36px] min-w-0 flex-[1_1_180px] rounded-md border border-[#6a6a67] bg-console px-2.5 text-base text-text placeholder:text-text-muted sm:text-sm"
          />
        </div>
      </div>
      {q.more > 0 ? (
        <p className="mt-1.5 px-3 text-[13px] text-text-muted">
          And {q.more} more: type a name or an identifier under &ldquo;Something else&rdquo;.
        </p>
      ) : null}
    </fieldset>
  );
}

/** The agent's question to its caller. Answering goes on with the same run. */
export function ClarifyCard({
  clarification,
  busy,
  onAnswer,
}: {
  clarification: NonNullable<AgentSnapshot["clarification"]>;
  /** Another turn of this thread is running, or the answer is on its way. */
  busy: boolean;
  onAnswer: (answers: AgentAnswer[]) => void;
}) {
  const { questions, why } = clarification;
  const [picks, setPicks] = useState<Pick[]>(() => questions.map(() => ({ on: null, text: "" })));
  const [missing, setMissing] = useState(false);

  const send = (e: FormEvent) => {
    e.preventDefault();
    const answers = questions.map((q, i) => toAnswer(i, q, picks[i]));
    if (answers.some((a) => a === null)) {
      setMissing(true);
      return;
    }
    onAnswer(answers as AgentAnswer[]);
  };

  return (
    <form onSubmit={send} noValidate className="flex flex-col gap-5">
      {questions.map((q, i) => (
        <Question
          key={q.question}
          q={q}
          pick={picks[i]}
          disabled={busy}
          onPick={(p) => {
            setMissing(false);
            setPicks((all) => all.map((old, j) => (j === i ? p : old)));
          }}
        />
      ))}
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2.5 px-3">
        <p className="m-0 text-[13px] text-text-muted">{why ? <>Why I&rsquo;m asking: {why}.</> : null}</p>
        <button
          type="submit"
          disabled={busy}
          className="ml-auto min-h-[44px] rounded-lg border-0 bg-primary px-5 font-mono text-[13px] font-semibold text-bg transition-colors hover:bg-[#5bb0a7] disabled:cursor-not-allowed disabled:opacity-50"
        >
          Continue
        </button>
      </div>
      <p role="alert" className="m-0 px-3 text-[13px] text-secondary empty:hidden">
        {missing ? (questions.length > 1 ? "Choose an answer for each question first." : "Choose an answer first.") : ""}
      </p>
    </form>
  );
}
