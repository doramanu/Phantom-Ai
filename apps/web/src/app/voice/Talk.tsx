"use client";

import { ArrowUp, Mic, Square } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { api } from "@/lib/api";
import LivingOrb from "@/components/LivingOrb";
import Sentence, { Example, isExample } from "@/components/Sentence";
import ReleaseLine from "@/components/ReleaseLine";
import { cn } from "@/lib/utils";
import type { ReleaseTest } from "../documents/[documentId]/ReleaseTests";
import { Words, type Word } from "../documents/[documentId]/Words";
import {
  canSpeak,
  HEARING_PROBLEMS,
  loadVoices,
  newRecognition,
  silence,
  speak,
  type Recognition,
} from "./speech";

type Item = { job_id: string; statement_id: string };
type Shown = {
  document_id: string;
  check_id: string;
  filename: string;
  statement: string | null;
  cited: string | null;
  quote: string | null;
  reason: string | null;
  test: ReleaseTest | null;
  words: Word[] | null;
  pr_url: string | null;
};
type Answer = { say: string; item: Item | null; shown: Shown | null };
type Line = { id: number; asked: string; answer: Answer | null; error?: string };

const EXAMPLES = [
  "What changed?",
  "Read the first problem",
  "Why?",
  "Since which release?",
  "What is the fix?",
  "Next",
];
// Understood right here, so they work at once.
const STOP = /^(stop|quiet|be quiet|silence|thanks|thank you|that is all|that's all)[.!]*$/i;
const REPEAT = /^(repeat( that| it)?|say (that|it) again|again|pardon|what)[.!?]*$/i;

const never = () => () => {};
const useCan = (check: () => boolean) => useSyncExternalStore(never, check, () => false);
const canListen = () =>
  "SpeechRecognition" in window || "webkitSpeechRecognition" in window;

/** The saved evidence for what was just said. */
function Evidence({ shown, sentence }: { shown: Shown; sentence?: string }) {
  return (
    <div className="mt-4 space-y-4 rounded-3xl border bg-card p-6 text-sm leading-relaxed break-words">
      <p>
        <span className="text-muted-foreground">The guide: </span>
        {isExample(shown.statement) ? <Example>{shown.cited ?? ""}</Example> : shown.statement}
      </p>
      {shown.cited && shown.cited !== shown.statement && !isExample(shown.statement) && (
        <p className="border-l-2 pl-2 whitespace-pre-wrap text-muted-foreground">{shown.cited}</p>
      )}
      <p>
        <span className="text-muted-foreground">
          {shown.quote ? "The release notes: " : "The reason: "}
        </span>
        <Sentence>{shown.quote || shown.reason || ""}</Sentence>
      </p>
      {shown.test && <ReleaseLine test={shown.test} />}
      {shown.words && (
        <p className="whitespace-pre-wrap">
          <span className="text-muted-foreground">The correction: </span>
          <Words words={shown.words} />
        </p>
      )}
      <p className="flex gap-3 text-xs">
        <Link
          href={`/documents/${shown.document_id}?check=${shown.check_id}${sentence ? `&sentence=${sentence}` : ""}`}
          className="underline"
        >
          Open {shown.filename}
        </Link>
        {shown.pr_url && (
          <a href={shown.pr_url} target="_blank" rel="noreferrer" className="underline">
            Draft pull request
          </a>
        )}
      </p>
    </div>
  );
}

export function Talk() {
  const listens = useCan(canListen);
  const speaks = useCan(canSpeak);
  const [lines, setLines] = useState<Line[]>([]);
  const [state, setState] = useState<"idle" | "listening" | "thinking" | "speaking">("idle");
  const [heard, setHeard] = useState("");
  const [typed, setTyped] = useState("");
  const [goOn, setGoOn] = useState(true);
  const [problem, setProblem] = useState<string | null>(null);
  const item = useRef<Item | null>(null);
  const last = useRef("");
  const ear = useRef<Recognition | null>(null);
  const turn = useRef(0);
  const goOnNow = useRef(true);
  const talk = useRef<HTMLDivElement>(null);

  /** Stops listening, speaking and waiting for an answer. Returns the new turn. */
  const quiet = useCallback(() => {
    turn.current += 1;
    const old = ear.current;
    ear.current = null;
    old?.abort();
    silence();
    setHeard("");
    setState("idle");
    return turn.current;
  }, []);

  useEffect(() => {
    loadVoices();
    return () => {
      quiet();
    };
  }, [quiet]);
  useEffect(() => {
    const box = talk.current;
    if (box) box.scrollTop = box.scrollHeight;
  }, [lines]);

  // Listening leads to an answer, and an answer leads to listening again.
  const listenRef = useRef<() => void>(() => {});

  const say = useCallback((text: string, byVoice: boolean) => {
    setState("speaking");
    speak(text, () => {
      setState("idle");
      if (byVoice && goOnNow.current) listenRef.current();
    });
  }, []);

  const ask = useCallback(
    async (question: string, byVoice: boolean) => {
      const mine = quiet();
      setProblem(null);
      if (!question || STOP.test(question)) return;
      if (REPEAT.test(question) && last.current) return say(last.current, byVoice);
      setState("thinking");
      setLines((all) => [...all, { id: mine, asked: question, answer: null }]);
      const finish = (more: Partial<Line>) =>
        setLines((all) => all.map((l) => (l.id === mine ? { ...l, ...more } : l)));
      try {
        const answer: Answer = await api("/api/voice", "POST", {
          question,
          item: item.current,
        });
        finish({ answer });
        if (mine !== turn.current) return;
        item.current = answer.item;
        last.current = answer.say;
        say(answer.say, byVoice);
      } catch (e) {
        finish({ error: (e as Error).message });
        if (mine === turn.current) setState("idle");
      }
    },
    [quiet, say]
  );

  const listen = useCallback(() => {
    quiet();
    setProblem(null);
    const recognition = newRecognition();
    if (!recognition) return;
    ear.current = recognition;
    let text = "";
    recognition.onresult = (e) => {
      if (ear.current !== recognition) return;
      const parts = Array.from(e.results);
      text = parts.map((r) => r[0].transcript).join("").trim();
      setHeard(text);
    };
    recognition.onerror = (e) => {
      if (ear.current === recognition) setProblem(HEARING_PROBLEMS[e.error] ?? null);
    };
    recognition.onend = () => {
      if (ear.current !== recognition) return;
      ear.current = null;
      setState("idle");
      if (text) ask(text.slice(0, 300), true);
    };
    try {
      recognition.start();
      setState("listening");
    } catch {
      quiet();
    }
  }, [ask, quiet]);

  useEffect(() => {
    listenRef.current = listen;
  }, [listen]);

  useEffect(() => {
    // A question that was typed on the home page.
    const question = new URLSearchParams(window.location.search).get("q")?.trim();
    if (!question) return;
    const timer = setTimeout(() => {
      window.history.replaceState(null, "", window.location.pathname);
      ask(question.slice(0, 300), false);
    }, 0);
    return () => clearTimeout(timer);
  }, [ask]);

  const busy = state !== "idle";
  const started = lines.length > 0;
  // Several questions about one problem share one card, under the newest answer.
  const about = (line: Line) => line.answer?.shown && line.answer.item?.statement_id;
  const hasCard = (line: Line, i: number) =>
    !lines.slice(i + 1).some((later) => about(later) === about(line));
  return (
    <div
      className={cn(
        "stars flex min-h-0 flex-1 flex-col text-foreground",
        !started && "overflow-y-auto"
      )}
    >
      <div
        className={cn(
          "flex flex-col items-center px-5 text-center",
          started ? "shrink-0 pt-3 pb-4" : "flex-[1_0_auto] justify-center py-4"
        )}
      >
        <LivingOrb
          mood={state === "idle" ? "calm" : state}
          // Smaller in a low window, so that the question, the answer and the text box still fit.
          className={cn(
            "shrink-0",
            started
              ? "w-32 sm:w-[clamp(4rem,calc(100dvh-33rem),11rem)]"
              : "w-[min(80vw,30dvh)] sm:w-[clamp(6rem,calc(100dvh-29rem),44dvh)]"
          )}
        />
        {!started && (
          <h1 className="mt-2 text-4xl font-semibold tracking-[-0.04em] text-balance sm:text-[clamp(2.25rem,7dvh,3.75rem)] sm:leading-[1.1]">
            What do you want to know?
          </h1>
        )}
        <p
          aria-live="polite"
          className={cn(
            "max-w-lg text-balance text-muted-foreground",
            started ? "min-h-6" : "mt-3 min-h-7 text-lg"
          )}
        >
          {state === "listening" && (heard || "Listening...")}
          {state === "thinking" && "Looking at the report..."}
          {state === "speaking" && "Speaking..."}
          {state === "idle" && !started && "Phantom only tells you what is in its saved report."}
        </p>
      </div>
      {started && (
        <div ref={talk} className="min-h-0 flex-1 overflow-y-auto border-t">
          <div className="mx-auto max-w-3xl space-y-10 px-5 py-8">
            {lines.map((line, i) => (
              <div key={line.id} className="space-y-4">
                <p className="ml-auto w-fit max-w-[85%] rounded-3xl bg-secondary px-5 py-2.5">
                  {line.asked}
                </p>
                {line.answer && (
                  <p className="text-xl leading-relaxed font-medium tracking-[-0.01em]">
                    {line.answer.say}
                  </p>
                )}
                {line.answer?.shown && hasCard(line, i) && (
                  <Evidence
                    shown={line.answer.shown}
                    sentence={line.answer.item?.statement_id}
                  />
                )}
                {line.error && (
                  <p role="alert" className="text-wrong">
                    {line.error}
                  </p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
      <div className="mx-auto w-full max-w-3xl shrink-0 space-y-4 px-5 pt-3 pb-6">
        {problem && (
          <p role="alert" className="text-center text-sm text-wrong">
            {problem}
          </p>
        )}
        <div className="flex flex-wrap justify-center gap-2">
          {EXAMPLES.map((example) => (
            <button
              key={example}
              onClick={() => ask(example, false)}
              className="rounded-full border px-3.5 py-1.5 text-sm text-muted-foreground hover:bg-secondary hover:text-foreground"
            >
              {example}
            </button>
          ))}
        </div>
        <form
          className="relative"
          onSubmit={(e) => {
            e.preventDefault();
            if (!typed.trim()) return;
            ask(typed.trim(), false);
            setTyped("");
          }}
        >
          <input
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            placeholder="Ask Phantom"
            aria-label="Question"
            maxLength={300}
            className="w-full rounded-full border bg-card py-4 pr-32 pl-6 text-base placeholder:text-muted-foreground"
          />
          <div className="absolute top-1/2 right-2.5 flex -translate-y-1/2 gap-2">
            {(listens || busy) && (
              <button
                type="button"
                onClick={busy ? quiet : listen}
                aria-label={busy ? "Stop" : "Talk to Phantom"}
                title={busy ? "Stop" : "Talk to Phantom"}
                className={cn(
                  "flex size-10 items-center justify-center rounded-full",
                  state === "listening" ? "bg-wrong text-background" : "bg-secondary"
                )}
              >
                {busy ? (
                  <Square className="size-3.5 fill-current" aria-hidden />
                ) : (
                  <Mic className="size-[18px]" aria-hidden />
                )}
              </button>
            )}
            <button
              aria-label="Ask"
              className="flex size-10 items-center justify-center rounded-full bg-primary text-primary-foreground hover:opacity-85"
            >
              <ArrowUp className="size-[18px]" aria-hidden />
            </button>
          </div>
        </form>
        {listens && (
          <label className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
            <input
              type="checkbox"
              checked={goOn}
              onChange={(e) => {
                setGoOn(e.target.checked);
                goOnNow.current = e.target.checked;
              }}
            />
            Listen again after each answer
          </label>
        )}
        <p className="mx-auto max-w-xl text-center text-xs text-balance text-muted-foreground">
          {listens
            ? "To turn speech into text, some browsers send the recording to their maker (Chrome: Google). Phantom never gets the recording."
            : "This browser cannot listen. Typing works, and Chrome or Edge can listen."}
          {!speaks && " This browser cannot speak, so read the answers here."}
        </p>
      </div>
    </div>
  );
}
