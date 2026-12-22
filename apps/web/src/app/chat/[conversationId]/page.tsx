"use client";

import { useState, useRef, useEffect } from "react";
import ResearchTrace, {
  teamFromSaved,
  type SavedTeam,
  type TeamState,
} from "@/components/ResearchTrace";
import { useParams } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { supabase } from "@/lib/supabase";
import Sidebar from "@/components/Sidebar";
import MessageContent from "@/components/MessageContent";
import ActionCards from "@/components/ActionCards";

type Source = {
  n: number;
  kind?: "document" | "web";
  document_id?: string | null;
  filename: string;
  url?: string | null;
  page: number | null;
  snippet: string;
};

type TraceStep = {
  n: number;
  thought: string;
  tool?: string;
  input?: Record<string, unknown>;
  observation?: string;
  ok?: boolean;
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
  question?: string;
  name?: string;
  notes?: string;
  verdict?: string;
  issues?: string[];
};

type Message = {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
  trace?: TraceStep[];
  team?: TeamState;
};

// Agent mode streams one JSON event per line (NDJSON).
async function readNdjson(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: AgentEvent) => void
) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newline = buffer.indexOf("\n");
    while (newline >= 0) {
      const line = buffer.slice(0, newline).trim();
      buffer = buffer.slice(newline + 1);
      if (line) {
        try {
          onEvent(JSON.parse(line));
        } catch {
          /* ignore a malformed line */
        }
      }
      newline = buffer.indexOf("\n");
    }
  }
}

// The API sends citations in a base64 JSON header so they arrive before the text.
function parseSources(header: string | null): Source[] | undefined {
  if (!header) return undefined;
  try {
    const bytes = Uint8Array.from(atob(header), (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return undefined;
  }
}

export default function ChatConversationPage() {
  const { user, loading } = useAuth();
  const params = useParams();
  const conversationId = params?.conversationId as string;

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [useDocuments, setUseDocuments] = useState(false);
  const [agentMode, setAgentMode] = useState(false);
  const [researchMode, setResearchMode] = useState(false);
  // Bumped when the agent proposes something, so its approval card appears.
  const [actionsVersion, setActionsVersion] = useState(0);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, actionsVersion]);

  useEffect(() => {
    if (!user || !conversationId) return;

    const loadHistory = async () => {
      setLoadingHistory(true);
      const { data } = await supabase.auth.getSession();
      const token = data.session?.access_token;

      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/api/conversations/${conversationId}/messages`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      const history = await res.json();
      setMessages(
        history.map(
          (m: {
            role: Message["role"];
            content: string;
            sources?: Source[] | null;
            trace?: TraceStep[] | SavedTeam | null;
          }) => ({
            role: m.role,
            content: m.content,
            sources: m.sources ?? undefined,
            // Agent messages save a list of steps; research saves a team object.
            trace: Array.isArray(m.trace) ? m.trace : undefined,
            team:
              m.trace && !Array.isArray(m.trace) && m.trace.mode === "research"
                ? teamFromSaved(m.trace)
                : undefined,
          })
        )
      );
      setLoadingHistory(false);
    };

    loadHistory();
  }, [user, conversationId]);

  const sendMessage = async () => {
    if (!input.trim() || streaming) return;

    const userMessage: Message = { role: "user", content: input };
    const newMessages = [...messages, userMessage];
    setMessages(newMessages);
    setInput("");
    setStreaming(true);

    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;

    const assistantMessage: Message = { role: "assistant", content: "" };
    setMessages([...newMessages, assistantMessage]);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          conversation_id: conversationId,
          messages: newMessages.map(({ role, content }) => ({ role, content })),
          use_documents: useDocuments && !agentMode && !researchMode,
          agent: agentMode && !researchMode,
          research: researchMode,
        }),
      });

      if (!res.ok) {
        const detail = await res
          .json()
          .then((b) => b.detail as string)
          .catch(() => null);
        throw new Error(detail || "Something went wrong. Please try again.");
      }
      if (!res.body) throw new Error("No response body");

      if ((res.headers.get("content-type") ?? "").includes("ndjson")) {
        const trace: TraceStep[] = [];
        let agentSources: Source[] | undefined;
        let text = "";
        const team: TeamState = { plan: [], researchers: {} };

        await readNdjson(res.body, (ev) => {
          if (researchMode) {
            const r = ev.agent
              ? (team.researchers[ev.agent] ??= { steps: [] })
              : undefined;
            const rStep = r?.steps.find((s) => s.n === ev.n);
            if (ev.type === "plan") {
              team.plan = ev.questions ?? [];
            } else if (r && ev.type === "thought") {
              r.steps.push({ n: ev.n ?? r.steps.length + 1, thought: ev.text ?? "" });
            } else if (r && rStep && ev.type === "tool_call") {
              rStep.tool = ev.tool;
              rStep.input = ev.input;
            } else if (r && rStep && ev.type === "observation") {
              rStep.observation = ev.text;
              rStep.ok = ev.ok;
            } else if (r && ev.type === "researcher_done") {
              r.done = true;
              r.ok = ev.ok;
              r.notes = ev.notes;
            } else if (ev.type === "stage") {
              team.stage = ev.name;
            } else if (ev.type === "critique") {
              team.critique = {
                verdict: ev.verdict ?? "approve",
                issues: ev.issues ?? [],
              };
            } else if (ev.type === "sources") {
              agentSources = ev.sources;
            } else if (ev.type === "token") {
              text += ev.text ?? "";
            } else if (ev.type === "error") {
              text = ev.message ?? "Something went wrong. Please try again.";
            }
            setMessages((prev) => {
              const updated = [...prev];
              updated[updated.length - 1] = {
                role: "assistant",
                content: text,
                sources: agentSources,
                team: structuredClone(team),
              };
              return updated;
            });
            return;
          }

          if (ev.type === "approval_required") {
            setActionsVersion((v) => v + 1);
            return;
          }
          const step = trace.find((s) => s.n === ev.n);
          if (ev.type === "thought") {
            trace.push({ n: ev.n ?? trace.length + 1, thought: ev.text ?? "" });
          } else if (ev.type === "tool_call" && step) {
            step.tool = ev.tool;
            step.input = ev.input;
          } else if (ev.type === "observation" && step) {
            step.observation = ev.text;
            step.ok = ev.ok;
          } else if (ev.type === "sources") {
            agentSources = ev.sources;
          } else if (ev.type === "token") {
            text += ev.text ?? "";
          } else if (ev.type === "error") {
            text = ev.message ?? "Something went wrong. Please try again.";
          }

          setMessages((prev) => {
            const updated = [...prev];
            updated[updated.length - 1] = {
              role: "assistant",
              content: text,
              sources: agentSources,
              trace: trace.map((s) => ({ ...s })),
            };
            return updated;
          });
        });
        return;
      }

      const sources = parseSources(res.headers.get("X-Sources"));

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let accumulated = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value, { stream: true });
        accumulated += chunk;

        setMessages((prev) => {
          const updated = [...prev];
          updated[updated.length - 1] = {
            role: "assistant",
            content: accumulated,
            sources,
          };
          return updated;
        });
      }
    } catch (err) {
      const message =
        err instanceof Error && err.message
          ? err.message
          : "Something went wrong. Please try again.";
      setMessages((prev) => {
        const updated = [...prev];
        updated[updated.length - 1] = {
          role: "assistant",
          content: message,
        };
        return updated;
      });
    } finally {
      setStreaming(false);
    }
  };

  if (loading) return <main className="p-8">Loading...</main>;

  if (!user) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p>
          Please <a href="/login" className="underline">log in</a>.
        </p>
      </main>
    );
  }

  return (
    <div className="flex h-screen">
      <Sidebar />

      <main className="flex-1 flex flex-col">
        <header className="border-b p-4">
          <h1 className="text-xl font-bold">Phantom AI</h1>
        </header>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {loadingHistory && <p className="text-gray-400">Loading chat...</p>}
          {!loadingHistory &&
            messages.map((msg, i) => (
              <div
                key={i}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[70%] rounded-lg p-3 ${
                    msg.role === "user"
                      ? "bg-black text-white"
                      : "bg-gray-100 text-black"
                  }`}
                >
                  {msg.team && (
                    <ResearchTrace
                      team={msg.team}
                      live={streaming && i === messages.length - 1}
                    />
                  )}
                  {msg.trace && msg.trace.length > 0 && (
                    <details
                      open={streaming && i === messages.length - 1}
                      className="mb-2 text-xs text-gray-600"
                    >
                      <summary className="cursor-pointer">
                        Agent steps ({msg.trace.length})
                      </summary>
                      <ol className="mt-1 space-y-1">
                        {msg.trace.map((step) => (
                          <li key={step.n}>
                            <span className="italic">{step.thought}</span>
                            {step.tool && (
                              <div className="font-mono">
                                {"->"} {step.tool}({JSON.stringify(step.input)})
                              </div>
                            )}
                            {step.observation && (
                              <div
                                className={
                                  step.ok === false
                                    ? "text-red-600"
                                    : "text-gray-500"
                                }
                              >
                                {step.observation}
                              </div>
                            )}
                          </li>
                        ))}
                      </ol>
                    </details>
                  )}
                  {msg.content ? (
                    <MessageContent content={msg.content} />
                  ) : streaming && i === messages.length - 1 ? (
                    "..."
                  ) : (
                    ""
                  )}
                  {msg.sources && msg.sources.length > 0 && (
                    <details className="mt-2 border-t pt-2 text-xs text-gray-600">
                      <summary className="cursor-pointer">
                        Sources ({msg.sources.length})
                      </summary>
                      <ol className="mt-1 space-y-1">
                        {msg.sources.map((src) => (
                          <li key={src.n}>
                            <span className="font-semibold">[{src.n}]</span>{" "}
                            {src.url ? (
                              <a
                                href={src.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="underline"
                              >
                                {src.filename}
                              </a>
                            ) : (
                              src.filename
                            )}
                            {src.page ? `, page ${src.page}` : ""}
                            <p className="text-gray-500">{src.snippet}...</p>
                          </li>
                        ))}
                      </ol>
                    </details>
                  )}
                </div>
              </div>
            ))}
          <ActionCards
            conversationId={conversationId}
            refreshKey={actionsVersion}
          />
          <div ref={bottomRef} />
        </div>

        <div className="flex flex-wrap gap-x-6 gap-y-1 border-t px-4 pt-3 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={agentMode && !researchMode}
              onChange={(e) => setAgentMode(e.target.checked)}
              disabled={streaming || researchMode}
            />
            Agent mode (search, documents, calculator, actions)
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={researchMode}
              onChange={(e) => setResearchMode(e.target.checked)}
              disabled={streaming}
            />
            Research team (planner, researchers, critic)
          </label>
          <label
            className={`flex items-center gap-2 ${agentMode || researchMode ? "opacity-50" : ""}`}
          >
            <input
              type="checkbox"
              checked={useDocuments && !agentMode && !researchMode}
              onChange={(e) => setUseDocuments(e.target.checked)}
              disabled={streaming || agentMode || researchMode}
            />
            Answer from my documents{" "}
            <a href="/documents" className="underline text-gray-500">
              (manage)
            </a>
          </label>
        </div>

        <div className="border-t p-4 flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && sendMessage()}
            placeholder="Message Phantom AI..."
            className="flex-1 rounded border p-2"
            disabled={streaming}
          />
          <button
            onClick={sendMessage}
            disabled={streaming}
            className="rounded bg-black px-4 py-2 text-white disabled:opacity-50"
          >
            Send
          </button>
        </div>
      </main>
    </div>
  );
}
