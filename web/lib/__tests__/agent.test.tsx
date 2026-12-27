import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AgentReply } from "@/components/center/AgentReply";
import { ClarifyCard, toAnswer } from "@/components/center/ClarifyCard";
import { InspectorContent } from "@/components/inspector/InspectorContent";
import { howRead, progress, youChose } from "../agent";
import { buildChatExport } from "../export";
import { buildRunFromStoredTurn } from "../rehydrate";
import { agentStarting, applyConversationEvent, emptyAccumulator, runInputsFromAccumulator } from "../runMachine";
import { buildRun } from "../adapt";
import type { AgentQuestion, AgentSnapshot, StoredTurn, WorkbenchRun } from "../types";

vi.mock("@/components/workbench/WorkbenchContext", () => ({
  useWorkbench: () => ({
    answerAgent: () => {}, switchAgent: () => {}, replaying: false, setComposerDraft: () => {},
    runs: [], activeRunId: "", activeTab: "trace", completedStages: 4, totalStages: 4, statusOf: (_: string, s: string) => s,
    focusStageId: null, focusNonce: 0,
  }),
}));

const QUESTION: AgentQuestion = {
  header: "Which Botnet?",
  question: "\"Botnet\" is the name of 2 entries. Which one do you mean?",
  allow_all: true,
  more: 0,
  options: [
    { label: "Botnet (T1583.005)", id: "T1583.005", kind: "SubTechnique", total: 1, detail: "Buy or rent." },
    { label: "Botnet (T1584.005)", id: "T1584.005", kind: "SubTechnique", total: 3, detail: "Compromise." },
  ],
};
const WAITING: AgentSnapshot = {
  run_id: "r_1", graph: "attack", state: "waiting", calls: 3, tool: "finish",
  clarification: { questions: [QUESTION], why: "the two lead to different answers" }, told: null, envelope: null,
};
const reading = (id: string, total: number | null) => ({ id, label: `Botnet (${id})`, kind: "SubTechnique", detail: "", total });
const DONE: AgentSnapshot = {
  ...WAITING, state: "done", told: [{ question: QUESTION.question, chosen: "Botnet (T1583.005)", id: "T1583.005" }],
  envelope: {
    run_id: "r_1", status: "answered", reason: null, alternatives: [],
    answer: { text: "One strategy: DET0837.", sets: [] },
    interpretations: [{ name: "Botnet", chosen: reading("T1583.005", 1), by: "caller", reason: "you chose it",
      others: [reading("T1584.005", 3), reading("T9999", 0)] }],
  },
};

function turn(agent: AgentSnapshot): WorkbenchRun {
  const acc = emptyAccumulator("Which strategies detect Botnet?", "query", "deterministic");
  applyConversationEvent(acc, { type: "agent", data: agent });
  return buildRun(runInputsFromAccumulator("q-1", acc));
}

describe("the clarification card", () => {
  it("groups native radio buttons under the question and names each entry with its identifier", () => {
    const html = renderToStaticMarkup(
      <ClarifyCard clarification={WAITING.clarification!} busy={false} onAnswer={() => {}} />,
    );
    expect(html).toContain("<fieldset");
    expect(html).toMatch(/<legend[^>]*>&quot;Botnet&quot; is the name of 2 entries/);
    expect(html.match(/type="radio"/g)).toHaveLength(4);
    expect(html).toMatch(/<label[^>]*><input type="radio"[^>]*>.*?Botnet \(T1583\.005\).*?<\/label>/);
    expect(html).toContain("sub technique");
    expect(html).toContain("1 result<");
    expect(html).toContain("3 results<");
    expect(html).toContain("All of them, listed separately");
    expect(html).toContain("Why I’m asking: the two lead to different answers.");
    expect(html).not.toContain("checked=");                             // nothing is suggested by being preselected
  });

  it("says how many entries are not shown", () => {
    const more = { questions: [{ ...QUESTION, more: 3 }], why: "" };
    expect(renderToStaticMarkup(<ClarifyCard clarification={more} busy={false} onAnswer={() => {}} />)).toContain("And 3 more");
  });

  it("turns a pick into exactly one kind of answer", () => {
    expect(toAnswer(0, QUESTION, { on: null, text: "" })).toBeNull();
    expect(toAnswer(0, QUESTION, { on: 1, text: "left over" })).toEqual({ question: 0, choice: "Botnet (T1584.005)" });
    expect(toAnswer(1, QUESTION, { on: "all", text: "" })).toEqual({ question: 1, all: true });
    expect(toAnswer(0, QUESTION, { on: "text", text: "  " })).toBeNull();
    expect(toAnswer(0, QUESTION, { on: "text", text: " T1584.005 " })).toEqual({ question: 0, text: "T1584.005" });
  });
});

describe("an agent turn", () => {
  it("shows the question while it waits and one line once answered", () => {
    const waiting = renderToStaticMarkup(<AgentReply run={turn(WAITING)} live={false} />);
    expect(waiting).toContain("Needs your answer");
    expect(waiting).toContain("<form");
    const done = renderToStaticMarkup(<AgentReply run={turn(DONE)} live={false} />);
    expect(done).not.toContain("<form");
    expect(done).toContain("You chose: Botnet (T1583.005)");
    expect(done).toContain("Show T1584.005 instead");
    expect(done).not.toContain("Show T9999 instead");                   // a reading that finds nothing is not offered
    expect(done).toContain("finds nothing");
  });

  it("offers to carry on only when nothing is running", () => {
    const running = turn({ ...agentStarting("attack"), run_id: "r_1", calls: 2, tool: "resolve_entity" });
    expect(renderToStaticMarkup(<AgentReply run={running} live />)).toContain("Working: 2 steps so far, last resolve entity");
    expect(renderToStaticMarkup(<AgentReply run={running} live={false} />)).toContain("Carry on");
  });

  it("folds a long answer without dropping a line", () => {
    const text = ["Many:", ...Array.from({ length: 60 }, (_, i) => `- T${i}`)].join("\n");
    const long = turn({ ...DONE, envelope: { ...DONE.envelope!, answer: { text, sets: [] } } });
    expect(renderToStaticMarkup(<AgentReply run={long} live={false} />)).toContain("Show 21 more lines");
    expect(buildChatExport("t", [long])).toContain("- T59");
  });

  it("is the same after a reload as it was live", () => {
    const user: StoredTurn = { id: "u", conversation_id: "c", seq: 0, role: "user", created_at: "2026-12-26T00:00:00Z",
      question: "Which strategies detect Botnet?", payload: null, mode: "query", drafter: "deterministic", route: null };
    const stored: StoredTurn = { ...user, id: "a", seq: 1, role: "assistant", payload: {
      final_answer: "", route: "graph", route_reason: "agent", resolved_question: "", validation: null, facts: [],
      status: "partial", exit_code: 1, events: [{ type: "agent", data: WAITING }] } };
    expect(buildRunFromStoredTurn(user, stored).agent).toEqual(turn(WAITING).agent);
  });

  it("keeps the question open when the answer could not be recorded", () => {
    const acc = emptyAccumulator("q", "query", "deterministic");
    applyConversationEvent(acc, { type: "agent", data: WAITING });
    applyConversationEvent(acc, { type: "error", data: { message: "The answer was not recorded." } });
    const html = renderToStaticMarkup(<AgentReply run={buildRun(runInputsFromAccumulator("q", acc))} live={false} />);
    expect(html).toContain("<form");
    expect(html).toContain("The answer was not recorded.");
  });

  it("leaves an ordinary turn without an agent field", () => {
    const acc = emptyAccumulator("q", "query", "deterministic");
    applyConversationEvent(acc, { type: "error", data: { message: "x" } });
    expect("agent" in buildRun(runInputsFromAccumulator("q", acc))).toBe(false);
  });
});

describe("the words", () => {
  it("say who decided and why", () => {
    const i = DONE.envelope!.interpretations[0];
    expect(howRead(i)).toBe("You chose Botnet (T1583.005).");
    expect(howRead({ ...i, by: "model", reason: "your question says \"rented\"" })).toBe(
      "I took “Botnet” to mean Botnet (T1583.005), because your question says \"rented\".");
    expect(howRead({ ...i, chosen: null })).toBe("You asked for every entry named “Botnet”.");
    expect(youChose([{ question: "", all: true }])).toBe("You chose: all of them, listed separately");
    expect(youChose([{ question: "", said: "the rented one" }])).toBe("You chose: “the rented one”");
    expect(progress(agentStarting("attack"))).toBe("Reading the question");
  });
});

describe("the inspector", () => {
  const show = (run: WorkbenchRun) => renderToStaticMarkup(<InspectorContent run={run} onClose={() => {}} />);

  it("claims no stages for an agent turn, waiting or done", () => {
    for (const agent of [WAITING, DONE]) {
      const html = show(turn(agent));
      expect(html).toContain("The steps behind an agent answer aren’t shown here yet.");
      expect(html).not.toMatch(/stages|specialists|Replay|Join Index/);
    }
  });

  it("shows any other turn as before", () => {
    const html = show(buildRun(runInputsFromAccumulator("q-2", emptyAccumulator("Which groups use T1059?", "query", "deterministic"))));
    expect(html).toContain("4 / 4 stages");
    expect(html).toContain("Replay");
    expect(html).toContain("Join Index");
    expect(html).not.toContain("agent answer");
  });
});
