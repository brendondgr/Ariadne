/** Words for agent turns (Era 2, Step 12). The command line says the same (`utils/agent/cli.py`). */

import type { AgentAnswerSet, AgentInterpretation, AgentSnapshot } from "./types";

/** `1 result`, `4 results`. */
export function resultCount(n: number): string {
  return `${n} result${n === 1 ? "" : "s"}`;
}

/** A schema label in words: `SubTechnique` -> `sub technique`. A rule and no list, so it holds for any graph;
 *  the same one as `words` in `utils/agent/catalog.py`, which writes the kinds inside sentences. */
export function kindWords(kind: string): string {
  return kind
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/([A-Z]+)([A-Z][a-z])/g, "$1 $2")
    .replace(/[^0-9A-Za-z]+/g, " ")
    .trim()
    .toLowerCase();
}

/** An agent answer as the page shows it: the heading of each list says its kind in words
 *  (`DetectionStrategy (1):` -> `Detection strategy (1):`). Only a line that is exactly the heading of one of
 *  the answer's own sets is touched, so names and sentences stay as they are. The stored text keeps its label.
 *  The heading is written by `compose_from_sets` in `utils/synthesis/composer.py`. */
export function shownText(text: string, sets: AgentAnswerSet[]): string {
  const heads = sets
    .filter((s) => s.kind)
    .map((s) => {
      const said = s.kind.split("|").map(kindWords).join(" or ");
      return { from: `${s.kind} (${s.ids.length.toLocaleString("en-US")})`, to: said.charAt(0).toUpperCase() + said.slice(1), kind: s.kind };
    });
  return text
    .split("\n")
    .map((line, i, all) => {
      if (i && all[i - 1].trim()) return line; // a heading opens its block
      const head = heads.find((h) => line.startsWith(h.from) && /^(: none|:|, incomplete: [\d,]+ of at least [\d,]+ held(: none|:))$/.test(line.slice(h.from.length)));
      return head ? head.to + line.slice(head.kind.length) : line;
    })
    .join("\n");
}

/** The heading of one entry's list in an answer that gives every entry: `Botnet (T1583.005): 1 result (...).`, the
 *  names of two entries when the question holds two shared names, and under it what tells the entry apart. */
export function listHead(block: string, labels: string[]): { names: string; count: string; rest: string[] } | null {
  let at = 0;
  for (;;) {
    const label = labels.find((l) => block.startsWith(l, at));
    if (!label) return null;
    at += label.length;
    if (block[at] === ":") break;
    if (!block.startsWith(", ", at)) return null;
    at += 2;
  }
  const [count, ...rest] = block.slice(at).split("\n");
  return { names: block.slice(0, at), count, rest };
}

/** How a shared name was read, as one sentence. */
export function howRead(i: AgentInterpretation): string {
  if (!i.chosen) return `You asked for every entry named “${i.name}”.`;
  if (i.by === "caller") return `You chose ${i.chosen.label}.`;
  return `I took “${i.name}” to mean ${i.chosen.label}, because ${i.reason}.`;
}

/** The message a press on "Only ..." or "Show ... instead" sends. The service stores the same words
 *  (`switch` in `api/services/agent.py`), so they stay after a reload. */
export function switchWords(from: AgentSnapshot, label: string): string {
  const every = from.envelope?.interpretations.some((i) => !i.chosen);
  return every ? `Show only ${label}` : `Show ${label} instead`;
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
