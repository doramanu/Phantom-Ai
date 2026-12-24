"use client";

import { ArrowUp } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import AppShell from "@/components/AppShell";
import { Fold, Loading, many } from "@/components/kit";
import LivingOrb from "@/components/LivingOrb";
import MessageContent from "@/components/MessageContent";
import Orb from "@/components/Orb";
import ResearchTrace, { Steps } from "@/components/ResearchTrace";
import { api, send } from "@/lib/api";
import { chatsChanged, startChat, takeFirstQuestion, type Mode } from "@/lib/chats";
import { cn } from "@/lib/utils";
import { fromSaved, readAnswer, type Message, type SavedMessage, type Source } from "./answer";

const MODES: { mode: Mode; label: string; ask: string }[] = [
  { mode: "chat", label: "Chat", ask: "Message Phantom" },
  { mode: "documents", label: "My guides", ask: "Ask your guides, and get the sources" },
  { mode: "agent", label: "Agent", ask: "Let it search the web and calculate" },
  { mode: "research", label: "Research", ask: "Give a team a question to research" },
];
// What the model sees of a long talk. The API takes no more than this in one message.
const REMEMBERED = 20;
const MAX_CHARS = 20_000;
// An answer that was not saved after this time will not come any more.
const WAIT_MS = 10 * 60_000;
const NEAR_END = 120;

function Work({ message, live }: { message: Message; live: boolean }) {
  if (message.team) return <ResearchTrace team={message.team} live={live} />;
  if (!message.trace?.length) return null;
  return (
    <Fold open={live} title={many(message.trace.length, "step")} className="mb-5">
      <Steps steps={message.trace} />
    </Fold>
  );
}

function Sources({ sources }: { sources?: Source[] }) {
  if (!sources?.length) return null;
  return (
    <Fold title={many(sources.length, "source")} className="mt-5">
      <ol className="pane divide-y px-5 text-sm">
        {sources.map((src) => (
          <li key={src.n} className="flex gap-4 py-4">
            <span className="font-mono text-muted-foreground">{src.n}</span>
            <div className="min-w-0 space-y-1 break-words">
              <p className="font-medium">
                {src.url ? (
                  <a
                    href={src.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline-offset-4 hover:underline"
                  >
                    {src.filename}
                  </a>
                ) : (
                  src.filename
                )}
                {src.page ? `, page ${src.page}` : ""}
              </p>
              <p className="leading-relaxed text-muted-foreground">{src.snippet}...</p>
            </div>
          </li>
        ))}
      </ol>
    </Fold>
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
      <Work message={message} live={live} />
      {message.content ? (
        <MessageContent content={message.content} />
      ) : (
        live && <Orb className="breathing size-5" />
      )}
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

  // Before it is drawn, so that a long chat does not flash its first messages.
  useLayoutEffect(() => {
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
        <div
          className={cn(
            "mx-auto max-w-3xl px-5",
            conversationId
              ? "space-y-10 py-10"
              : "flex min-h-full flex-col items-center justify-center pb-6 text-center"
          )}
        >
          {conversationId ? (
            <h1 className="sr-only">Chat</h1>
          ) : (
            <>
              <LivingOrb
                mood={answering ? "thinking" : "calm"}
                className="w-[min(60vw,34dvh)] shrink-0"
              />
              <h1 className="text-3xl font-semibold tracking-[-0.035em] text-balance sm:text-[44px] sm:leading-tight">
                What are we working on?
              </h1>
            </>
          )}
          {!loaded && !error && <Loading>Opening the chat...</Loading>}
          {messages.map((message, i) => (
            <Bubble
              key={i}
              message={message}
              live={answering && i === messages.length - 1}
            />
          ))}
          {waiting && !answering && (
            <Loading>Phantom is still writing the answer...</Loading>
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
        <form
          className="pane p-2 focus-within:border-muted-foreground"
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
            placeholder={MODES.find((m) => m.mode === mode)!.ask}
            aria-label="Message"
            className="block field-sizing-content max-h-48 min-h-12 w-full resize-none bg-transparent px-4 pt-3 pb-2 text-base outline-none placeholder:text-muted-foreground"
          />
          <div className="flex items-center justify-between gap-2">
            <fieldset disabled={answering} className="flex min-w-0 overflow-x-auto p-0.5 text-[13px]">
              <legend className="sr-only">How Phantom answers</legend>
              {MODES.map((m) => (
                <label
                  key={m.mode}
                  title={m.ask}
                  className={cn(
                    "shrink-0 cursor-pointer rounded-full px-3 py-1.5 has-focus-visible:outline-2 has-focus-visible:outline-ring sm:px-3.5",
                    mode === m.mode
                      ? "bg-secondary font-medium"
                      : "text-muted-foreground hover:text-foreground"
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
            <button
              disabled={busy || !input.trim()}
              aria-label="Send"
              className="flex size-10 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground not-disabled:hover:opacity-85 disabled:opacity-30"
            >
              <ArrowUp className="size-[18px]" aria-hidden />
            </button>
          </div>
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
