import {
  teamFromSaved,
  type SavedTeam,
  type TeamState,
  type TeamStep,
} from "@/components/ResearchTrace";

export type Source = {
  n: number;
  kind?: "document" | "web";
  document_id?: string | null;
  filename: string;
  url?: string | null;
  page: number | null;
  snippet: string;
};
export type Message = {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  trace?: TeamStep[];
  team?: TeamState;
  /** An error in place of an answer. It is not part of the talk. */
  failed?: boolean;
};
export type SavedMessage = {
  role: Message["role"];
  content: string;
  created_at: string;
  sources?: Source[] | null;
  trace?: TeamStep[] | SavedTeam | null;
};
type AgentEvent = {
  type: string;
  n?: number;
  text?: string;
  tool?: string;
  input?: Record<string, unknown>;
  ok?: boolean;
  sources?: Source[];
  message?: string;
  agent?: string;
  questions?: string[];
  name?: string;
  notes?: string;
  verdict?: string;
  issues?: string[];
};

export function fromSaved({ role, content, sources, trace }: SavedMessage): Message {
  return {
    role,
    content,
    sources: sources ?? undefined,
    // Agent answers save a list of steps; research saves a team object.
    trace: Array.isArray(trace) ? trace : undefined,
    team:
      trace && !Array.isArray(trace) && trace.mode === "research"
        ? teamFromSaved(trace)
        : undefined,
  };
}

// The API sends citations in a base64 JSON header so they arrive before the text.
function sourcesFrom(header: string | null): Source[] | undefined {
  if (!header) return undefined;
  try {
    const bytes = Uint8Array.from(atob(header), (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return undefined;
  }
}

function addStep(steps: TeamStep[], ev: AgentEvent) {
  const step = steps.find((s) => s.n === ev.n);
  if (ev.type === "thought") {
    steps.push({ n: ev.n ?? steps.length + 1, thought: ev.text ?? "" });
  } else if (ev.type === "tool_call" && step) {
    step.tool = ev.tool;
    step.input = ev.input;
  } else if (ev.type === "observation" && step) {
    step.observation = ev.text;
    step.ok = ev.ok;
  }
}

function addToTeam(team: TeamState, ev: AgentEvent) {
  if (ev.agent) {
    const researcher = (team.researchers[ev.agent] ??= { steps: [] });
    addStep(researcher.steps, ev);
    if (ev.type === "researcher_done") {
      Object.assign(researcher, { done: true, ok: ev.ok, notes: ev.notes });
    }
  } else if (ev.type === "plan") {
    team.plan = ev.questions ?? [];
  } else if (ev.type === "stage") {
    team.stage = ev.name;
  } else if (ev.type === "critique") {
    team.critique = { verdict: ev.verdict ?? "unverified", issues: ev.issues ?? [] };
  }
}

async function readPieces(res: Response, onPiece: (text: string) => void) {
  if (!res.body) throw new Error("There was no answer.");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    onPiece(value);
  }
}

/** Reads an answer while it is written. Throws if the connection breaks before the end;
 *  the server finishes and saves the answer then. */
export async function readAnswer(res: Response, show: (message: Message) => void) {
  const answer: Message = {
    role: "assistant",
    content: "",
    sources: sourcesFrom(res.headers.get("X-Sources")),
  };
  if (!(res.headers.get("content-type") ?? "").includes("ndjson")) {
    return readPieces(res, (text) => {
      answer.content += text;
      show({ ...answer });
    });
  }

  // Agents and the research team send one JSON event per line.
  let rest = "";
  let ended = false;
  await readPieces(res, (text) => {
    const lines = (rest + text).split("\n");
    rest = lines.pop() ?? "";
    for (const line of lines) {
      if (!line.trim()) continue;
      const ev: AgentEvent = JSON.parse(line);
      if (ev.type === "sources") answer.sources = ev.sources;
      else if (ev.type === "token") answer.content += ev.text ?? "";
      else if (ev.type === "done") ended = true;
      else if (ev.type === "error") {
        ended = true;
        answer.failed = true;
        answer.content = ev.message ?? "Something went wrong. Try again.";
      } else if (ev.agent || ["plan", "stage", "critique"].includes(ev.type)) {
        addToTeam((answer.team ??= { plan: [], researchers: {} }), ev);
      } else addStep((answer.trace ??= []), ev);
    }
    show(structuredClone(answer));
  });
  if (!ended) throw new Error("The connection broke.");
}
