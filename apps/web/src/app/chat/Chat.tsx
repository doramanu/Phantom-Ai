"use client";

import { ArrowUp } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import AppShell from "@/components/AppShell";
import MessageContent from "@/components/MessageContent";
import ResearchTrace from "@/components/ResearchTrace";
import { api, send } from "@/lib/api";
import { chatsChanged, startChat, takeFirstQuestion, type Mode } from "@/lib/chats";
import { cn } from "@/lib/utils";
import { fromSaved, readAnswer, type Message, type SavedMessage, type Source } from "./answer";

const MODES: { mode: Mode; label: string; help: string }[] = [
  { mode: "chat", label: "Chat", help: "Answers at once." },
  { mode: "documents", label: "My guides", help: "Answers from your guides, with sources." },
  { mode: "agent", label: "Agent", help: "Can search the web and your guides, and calculate." },
  { mode: "research", label: "Research team", help: "Plans, researches and checks. Slower." },
];
// What the model sees of a long talk. The API takes no more than this in one message.
const REMEMBERED = 20;
const MAX_CHARS = 20_000;
// An answer that was not saved after this time will not come any more.
const WAIT_MS = 10 * 60_000;
const NEAR_END = 120;

function Steps({ message, live }: { message: Message; live: boolean }) {
  if (message.team) return <ResearchTrace team={message.team} live={live} />;
  if (!message.trace?.length) return null;
  return (
    <details open={live} className="mb-2 text-xs text-muted-foreground">
      <summary>Agent steps ({message.trace.length})</summary>
      <ol className="mt-1 space-y-1">
        {message.trace.map((step) => (
          <li key={step.n}>
            <span className="italic">{step.thought}</span>
            {step.tool && (
              <div className="font-mono">
                {"->"} {step.tool}({JSON.stringify(step.input)})
              </div>
            )}
            {step.observation && (
              <div className={step.ok === false ? "text-wrong" : undefined}>
                {step.observation}
              </div>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}

function Sources({ sources }: { sources?: Source[] }) {
  if (!sources?.length) return null;
  return (
    <details className="mt-2 border-t pt-2 text-xs text-muted-foreground">
      <summary>Sources ({sources.length})</summary>
      <ol className="mt-1 space-y-1">
        {sources.map((src) => (
          <li key={src.n}>
            <span className="font-semibold">[{src.n}]</span>{" "}
            {src.url ? (
              <a href={src.url} target="_blank" rel="noopener noreferrer" className="underline">
                {src.filename}
              </a>
            ) : (
              src.filename
            )}
            {src.page ? `, page ${src.page}` : ""}
            <p>{src.snippet}...</p>
          </li>
        ))}
      </ol>
    </details>
  );
}

function Bubble({ message, live }: { message: Message; live: boolean }) {
  if (message.role === "user") {
    return (
      <p className="ml-auto w-fit max-w-[85%] rounded-3xl bg-secondary px-5 py-2.5 break-words whitespace-pre-wrap">
        {message.content}
      </p>
    );
  }
  return (
    <div className={cn("min-w-0 break-words", message.failed && "text-wrong")}>
      <Steps message={message} live={live} />
      {message.content ? <MessageContent content={message.content} /> : live && "..."}
      <Sources sources={message.sources} />
    </div>
  );
}

function Talk({ conversationId }: { conversationId?: string }) {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [mode, setMode] = useState<Mode>("chat");
  const [loaded, setLoaded] = useState(!conversationId);
  const [answering, setAnswering] = useState(false);
  // The answer is still being written on the server, for a page that was closed.
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const connection = useRef<AbortController | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const atEnd = useRef(true);

  useEffect(() => {
    if (atEnd.current && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [messages, waiting]);

  const load = useCallback(async () => {
    try {
      const saved: SavedMessage[] = await api(`/api/conversations/${conversationId}/messages`);
      const last = saved.at(-1);
      const open = last?.role === "user";
      const late = open && Date.now() - new Date(last.created_at).getTime() > WAIT_MS;
      setMessages(saved.map(fromSaved));
      setWaiting(open && !late);
      setError(late ? "The last question got no answer. Ask it again." : null);
      setLoaded(true);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [conversationId]);

  const ask = useCallback(
    async (text: string, how: Mode, before: Message[]) => {
      const talk: Message[] = [...before, { role: "user", content: text }];
      const show = (answer: Message) => setMessages([...talk, answer]);
      const mine = new AbortController();
      connection.current = mine;
      atEnd.current = true;
      setError(null);
      setAnswering(true);
      show({ role: "assistant", content: "" });

      const recent = talk.filter((m) => m.content && !m.failed).slice(-REMEMBERED);
      if (recent[0].role === "assistant") recent.shift(); // models want a question first

      let started = false;
      try {
        const res = await send("/api/chat", {
          method: "POST",
          signal: mine.signal,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            conversation_id: conversationId,
            messages: recent.map((m) => ({
              role: m.role,
              content: m.content.slice(0, MAX_CHARS),
            })),
            use_documents: how === "documents",
            agent: how === "agent",
            research: how === "research",
          }),
        });
        started = true;
        await readAnswer(res, show);
      } catch (e) {
        if (mine.signal.aborted) return; // the page was left
        if (started) {
          setWaiting(true); // the server goes on alone
          await load();
        } else {
          // Nothing was saved: the question goes back to where it can be sent again.
          setMessages(before);
          setInput((now) => now || text);
          setError((e as Error).message);
        }
      }
      setAnswering(false);
      chatsChanged();
      // The title of a new chat is written after its first answer.
      if (before.length === 0) setTimeout(chatsChanged, 4000);
    },
    [conversationId, load]
  );

  useEffect(() => {
    if (!conversationId) return;
    // Deferred: React runs effects twice in development.
    const timer = setTimeout(() => {
      const question = takeFirstQuestion(conversationId);
      if (!question) return load();
      setMode(question.mode);
      setLoaded(true);
      ask(question.text, question.mode, []);
    }, 0);
    return () => clearTimeout(timer);
  }, [conversationId, load, ask]);
  useEffect(() => () => connection.current?.abort(), []);

  useEffect(() => {
    if (!waiting || answering) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [waiting, answering, load]);

  const busy = !loaded || answering || waiting;
  const submit = async () => {
    const text = input.trim();
    if (!text || busy) return;
    if (conversationId) {
      setInput("");
      return ask(text, mode, messages);
    }
    setAnswering(true);
    setError(null);
    try {
      router.replace(`/chat/${await startChat({ text, mode })}`);
    } catch (e) {
      setError((e as Error).message);
      setAnswering(false);
    }
  };

  return (
    <>
      <div
        ref={box}
        onScroll={(e) => {
          const { scrollHeight, scrollTop, clientHeight } = e.currentTarget;
          atEnd.current = scrollHeight - scrollTop - clientHeight < NEAR_END;
        }}
        className="min-h-0 flex-1 overflow-y-auto"
      >
        <div className="mx-auto max-w-3xl space-y-8 px-5 py-8">
          <h1 className={messages.length ? "sr-only" : "text-3xl font-semibold tracking-tight"}>
            {conversationId ? "Chat" : "New chat"}
          </h1>
          {!loaded && !error && <p className="text-muted-foreground">Loading chat...</p>}
          {messages.map((message, i) => (
            <Bubble
              key={i}
              message={message}
              live={answering && i === messages.length - 1}
            />
          ))}
          {waiting && !answering && (
            <p className="text-muted-foreground">Phantom is still writing the answer...</p>
          )}
        </div>
      </div>

      <div className="mx-auto w-full max-w-3xl space-y-3 px-5 pt-3 pb-6">
        <p role="status" className="sr-only">
          {answering ? "Phantom is writing." : ""}
        </p>
        {error && (
          <p role="alert" className="text-sm text-wrong">
            {error}{" "}
            {!loaded && (
              <button onClick={load} className="underline">
                Try again
              </button>
            )}
          </p>
        )}
        <fieldset disabled={answering} className="flex flex-wrap gap-2 text-sm">
          <legend className="sr-only">How Phantom answers</legend>
          {MODES.map((m) => (
            <label
              key={m.mode}
              className={cn(
                "cursor-pointer rounded-full border px-3.5 py-1.5 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-ring",
                mode === m.mode ? "bg-secondary font-medium" : "text-muted-foreground"
              )}
            >
              <input
                type="radio"
                name="mode"
                checked={mode === m.mode}
                onChange={() => setMode(m.mode)}
                className="sr-only"
              />
              {m.label}
            </label>
          ))}
        </fieldset>
        <p className="text-xs text-muted-foreground">
          {MODES.find((m) => m.mode === mode)!.help}{" "}
          {mode === "documents" && (
            <Link href="/documents" className="underline">
              See your guides
            </Link>
          )}
        </p>
        <form
          className="relative"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
              e.preventDefault();
              submit();
            }}
            rows={1}
            maxLength={MAX_CHARS}
            placeholder="Message Phantom"
            aria-label="Message"
            className="block field-sizing-content max-h-48 min-h-14 w-full resize-none rounded-3xl border bg-card py-4 pr-16 pl-6 text-base placeholder:text-muted-foreground"
          />
          <button
            disabled={busy || !input.trim()}
            aria-label="Send"
            className="absolute right-2 bottom-2 flex size-10 items-center justify-center rounded-full bg-primary text-primary-foreground hover:opacity-85 disabled:opacity-40"
          >
            <ArrowUp className="size-[18px]" aria-hidden />
          </button>
        </form>
      </div>
    </>
  );
}

/** One chat, or an empty page that becomes a chat with its first question. */
export default function Chat({ conversationId }: { conversationId?: string }) {
  return (
    <AppShell flush>
      <Talk key={conversationId} conversationId={conversationId} />
    </AppShell>
  );
}
