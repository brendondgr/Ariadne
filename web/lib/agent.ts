/** Words for agent turns (Era 2, Step 12). The command line says the same (`utils/agent/cli.py`). */

import type { AgentInterpretation, AgentSnapshot } from "./types";

/** `1 result`, `4 results`. */
export function resultCount(n: number): string {
  return `${n} result${n === 1 ? "" : "s"}`;
}

/** A schema label in words: `SubTechnique` -> `sub technique`. */
export function kindWords(kind: string): string {
  return kind
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[^0-9A-Za-z]+/g, " ")
    .trim()
    .toLowerCase();
}

/** How a shared name was read, as one sentence. */
export function howRead(i: AgentInterpretation): string {
  if (!i.chosen) return `You asked for every entry named “${i.name}”.`;
  if (i.by === "caller") return `You chose ${i.chosen.label}.`;
  return `I took “${i.name}” to mean ${i.chosen.label}, because ${i.reason}.`;
}

/** What the caller answered, as one line. */
export function youChose(told: NonNullable<AgentSnapshot["told"]>): string {
  const said = told.map((t) => (t.all ? "all of them, listed separately" : (t.chosen ?? `“${t.said ?? ""}”`)));
  return `You chose: ${said.join("; ")}`;
}

/** What a running turn is doing, from the last tool it used. */
export function progress(a: AgentSnapshot): string {
  if (!a.calls) return "Reading the question";
  const steps = `${a.calls} step${a.calls === 1 ? "" : "s"} so far`;
  return a.tool ? `Working: ${steps}, last ${a.tool.replace(/_/g, " ")}` : `Working: ${steps}`;
}
