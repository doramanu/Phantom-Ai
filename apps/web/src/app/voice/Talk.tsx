"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { supabase } from "@/lib/supabase";
import { TestOutcome, type ReleaseTest } from "../documents/[documentId]/ReleaseTests";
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

async function askPhantom(question: string, item: Item | null): Promise<Answer> {
  const { data } = await supabase.auth.getSession();
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/voice`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${data.session?.access_token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ question, item }),
  });
  if (!res.ok) throw new Error("I could not reach the report. Please try again.");
  return res.json();
}

/** The saved evidence for what was just said. */
function Evidence({ shown }: { shown: Shown }) {
  return (
    <div className="mt-2 space-y-2 rounded border p-3 text-sm break-words">
      <p>
        <span className="text-gray-500">The guide: </span>
        {shown.statement}
      </p>
      {shown.cited && shown.cited !== shown.statement && (
        <p className="border-l-2 pl-2 whitespace-pre-wrap text-gray-600">{shown.cited}</p>
      )}
      <p>
        <span className="text-gray-500">
          {shown.quote ? "The release notes: " : "The reason: "}
        </span>
        {shown.quote || shown.reason}
      </p>
      {shown.test && <TestOutcome test={shown.test} />}
      {shown.words && (
        <p className="whitespace-pre-wrap">
          <span className="text-gray-500">The correction: </span>
          <Words words={shown.words} />
        </p>
      )}
      <p className="flex gap-3 text-xs">
        <Link href={`/documents/${shown.document_id}`} className="underline">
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
        const answer = await askPhantom(question, item.current);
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
  // Several questions about one problem share one card, under the newest answer.
  const about = (line: Line) => line.answer?.shown && line.answer.item?.statement_id;
  const hasCard = (line: Line, i: number) =>
    !lines.slice(i + 1).some((later) => about(later) === about(line));
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={talk} className="min-h-0 flex-1 overflow-y-auto">
        <div className="max-w-3xl space-y-4 p-4">
          {lines.length === 0 && (
            <p className="text-sm text-gray-500">
              Ask what changed. Phantom answers from its saved report, so every answer
              can be checked.
            </p>
          )}
          {lines.map((line, i) => (
            <div key={line.id}>
              <p className="text-sm text-gray-500">You: {line.asked}</p>
              {line.answer && <p>{line.answer.say}</p>}
              {line.answer?.shown && hasCard(line, i) && <Evidence shown={line.answer.shown} />}
              {line.error && (
                <p role="alert" className="text-sm text-red-600">
                  {line.error}
                </p>
              )}
            </div>
          ))}
        </div>
      </div>
      <div className="max-w-3xl space-y-3 border-t p-4">
        <p aria-live="polite" className="h-5 truncate text-sm text-gray-500">
          {state === "listening" && (heard || "Listening...")}
          {state === "thinking" && "Looking at the report..."}
          {state === "speaking" && "Speaking..."}
        </p>
        {problem && (
          <p role="alert" className="text-sm text-red-600">
            {problem}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-3">
          {(listens || busy) && (
            <button
              onClick={busy ? quiet : listen}
              className={`rounded-full px-6 py-3 text-white ${
                state === "listening" ? "bg-red-600" : "bg-black"
              }`}
            >
              {busy ? "Stop" : "Talk to Phantom"}
            </button>
          )}
          {listens && (
            <label className="flex items-center gap-2 text-sm">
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
        </div>
        <form
          className="flex gap-2"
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
            placeholder="Or type a question"
            aria-label="Question"
            maxLength={300}
            className="min-w-0 flex-1 rounded border px-3 py-2 text-sm"
          />
          <button className="rounded border px-3 py-2 text-sm">Ask</button>
        </form>
        <div className="flex flex-wrap gap-2">
          {EXAMPLES.map((example) => (
            <button
              key={example}
              onClick={() => ask(example, false)}
              className="rounded-full border px-3 py-1 text-xs"
            >
              {example}
            </button>
          ))}
        </div>
        <p className="text-xs text-gray-500">
          {listens
            ? "To turn speech into text, some browsers send the recording to their maker (Chrome: Google). Phantom never gets the recording."
            : "This browser can not listen. Typing works, and Chrome or Edge can listen."}
          {!speaks && " This browser can not speak, so read the answers here."}
        </p>
      </div>
    </div>
  );
}
