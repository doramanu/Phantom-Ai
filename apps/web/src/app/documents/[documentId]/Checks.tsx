"use client";

import { ChevronDown } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { GuideLine } from "@/components/GuideLine";
import {
  button,
  day,
  Field,
  input,
  Loading,
  many,
  Notice,
  subtitle,
  useConfirm,
} from "@/components/kit";
import Sentence, { Example, isExample } from "@/components/Sentence";
import { cn } from "@/lib/utils";
import { call } from "./api";
import { FixBox, type Fix } from "./FixBox";
import {
  ReleaseForm,
  TestOutcome,
  type ReleaseRun,
  type ReleaseTest,
} from "./ReleaseTests";
import { Words, type Word } from "./Words";

export type Check = {
  id: string;
  title: string;
  version: number;
  status: "working" | "ready" | "failed";
  note: string | null;
  created_at: string;
};

type Result = {
  statement_id: string;
  verdict: "wrong" | "unsure" | "true";
  quote: string | null;
  reason: string | null;
  dismissed_at: string | null; // the user said that this alarm was false
  statements: { content: string; cited: string; page: number | null };
};

type Details = {
  results: Result[];
  release_run: ReleaseRun | null;
  release_tests: ReleaseTest[];
  can_run_tests: boolean;
  alarms_to_test: number;
  fixes: Fix[];
  pr_repos: string[];
  source: { repo: string; path: string } | null; // the file it was fetched from
};

const GROUPS = [
  {
    verdict: "wrong",
    title: "Wrong now",
    help: "The change contradicts these. Each one shows the words that prove it.",
    color: "text-wrong",
  },
  {
    verdict: "unsure",
    title: "Needs a look",
    help: "The change touches these, but Phantom could not settle them.",
    color: "text-unsure",
  },
  {
    verdict: "true",
    title: "No problem found",
    help: "Phantom saw nothing in the change against these. It can miss things.",
    color: "",
  },
] as const;

/** One alarm: the guide's own words, the proof, and what to do about it. */
function Alarm({
  r,
  here,
  words,
  against,
  test,
  children,
}: {
  r: Result;
  here: boolean;
  words: Word[] | null;
  against: string;
  test?: ReleaseTest;
  children?: React.ReactNode;
}) {
  const { content, cited, page } = r.statements;
  const example = isExample(content);
  const card = useRef<HTMLLIElement>(null);
  // The sentence that a link from the home page or the voice page is about.
  useEffect(() => {
    if (here) card.current?.scrollIntoView({ block: "center" });
  }, [here]);
  return (
    <li
      ref={card}
      id={`s-${r.statement_id}`}
      className={cn(
        "pane scroll-mt-6 space-y-6 p-6 break-words target:border-muted-foreground sm:p-8",
        here && "border-muted-foreground"
      )}
    >
      <div className="space-y-2">
        <blockquote className="text-lg leading-relaxed font-medium tracking-[-0.01em] whitespace-pre-line sm:text-xl sm:leading-relaxed">
          {words ? (
            <Words words={words} />
          ) : example ? (
            <Example>{cited}</Example>
          ) : (
            <Sentence>{cited}</Sentence>
          )}
        </blockquote>
        {(content !== cited || page !== null) && !example && (
          <p className="text-sm leading-relaxed text-muted-foreground">
            {content !== cited && <>It claims: <Sentence>{content}</Sentence> </>}
            {page !== null && `Page ${page}.`}
          </p>
        )}
      </div>
      {test && <TestOutcome test={test} />}
      {(r.quote || r.reason) && (
        <dl className="space-y-1 text-sm leading-relaxed">
          {r.quote && (
            <div>
              <dt className="inline text-muted-foreground">{against} says: </dt>
              <dd className="inline">&ldquo;<Sentence>{r.quote}</Sentence>&rdquo;</dd>
            </div>
          )}
          {r.reason && (
            <div>
              <dt className="inline text-muted-foreground">Why: </dt>
              <dd className="inline"><Sentence>{r.reason}</Sentence></dd>
            </div>
          )}
        </dl>
      )}
      {children}
    </li>
  );
}

function Results({
  path,
  check,
  order,
  sentence,
}: {
  path: string;
  check: Check;
  order: string[];
  sentence: string | null;
}) {
  const [details, setDetails] = useState<Details | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const checking = check.status === "working";
  const working =
    checking ||
    details?.release_run?.status === "working" ||
    !!details?.fixes.some((f) => f.status === "writing");

  const load = useCallback(async () => {
    try {
      setDetails(await call(path));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [path]);

  // Runs again when the work ends, so the last results are never missed.
  useEffect(() => {
    const first = setTimeout(load, 0);
    const timer = working ? setInterval(load, 3000) : undefined;
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load, working]);

  const test = async (action: string, body?: object, method = "POST") => {
    setBusy(true);
    try {
      await call(`${path}/${action}`, {
        method,
        headers: { "Content-Type": "application/json" },
        body: body && JSON.stringify(body),
      });
      await load();
    } catch (e) {
      await load(); // a failed approval leaves its reason next to the fix
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!details) return error ? <Notice>{error}</Notice> : <Loading>Opening the check...</Loading>;

  const { release_run: run, release_tests: tests, alarms_to_test: alarms } = details;
  const place = new Map(order.map((id, i) => [id, i]));
  const results = details.results.toSorted(
    (a, b) => (place.get(a.statement_id) ?? 0) - (place.get(b.statement_id) ?? 0)
  );
  const dismissed = results.filter((r) => r.dismissed_at);
  const group = (verdict: string) =>
    results.filter((r) => r.verdict === verdict && !r.dismissed_at);
  const number = (verdict: string) => group(verdict).length;
  const judge = (id: string, dismissed: boolean) =>
    test(`alarms/${id}`, { dismissed }, "PUT");
  const [wrong, unsure] = [number("wrong"), number("unsure")];
  const headline = checking
    ? `${results.length} checked so far...`
    : wrong > 0
      ? `${many(wrong, "statement")} ${wrong === 1 ? "is" : "are"} wrong now${unsure ? `, and ${unsure} may be` : ""}.`
      : unsure > 0
        ? `${many(unsure, "statement")} may be wrong.`
        : dismissed.length > 0
          ? "No open problem."
          : "No problem found.";
  return (
    <div className="space-y-10">
      <header className="space-y-5">
        <div className="space-y-1">
          <h2 className="text-2xl font-semibold tracking-tight text-balance sm:text-[28px]">
            {headline}
          </h2>
          <p className="text-muted-foreground">
            {many(results.length, "statement")} checked against {check.title}, in the order of the
            guide.
          </p>
        </div>
        <GuideLine
          marks={results.map((r) => ({
            id: r.statement_id,
            verdict: r.dismissed_at ? "true" : r.verdict,
            label: r.statements.content,
          }))}
        />
      </header>
      {/* The button that was pressed can be far down the page. */}
      <div className="sticky top-4 z-20 empty:hidden">
        <Notice>{error}</Notice>
      </div>
      {check.status === "ready" && alarms > 0 && (
        <ReleaseForm
          run={run}
          tests={tests}
          alarms={alarms}
          available={details.can_run_tests}
          busy={busy}
          start={(body) => test("release-run", body)}
          resume={() => test("release-run/continue")}
        />
      )}
      {GROUPS.map(({ verdict, title, help, color }) => {
        const found = group(verdict);
        if (found.length === 0) return null;
        if (verdict === "true") {
          return (
            <details key={verdict} className="group pane">
              <summary className="flex items-center justify-between gap-4 rounded-3xl p-6 sm:px-8">
                <span>
                  <span className="font-medium">
                    {title} <span className="text-muted-foreground">{found.length}</span>
                  </span>
                  <span className="block text-sm text-muted-foreground">{help}</span>
                </span>
                <ChevronDown
                  className="size-5 shrink-0 text-muted-foreground transition-transform group-open:rotate-180"
                  aria-hidden
                />
              </summary>
              <ul className="divide-y border-t px-6 sm:px-8">
                {found.map((r) => (
                  <li key={r.statement_id} className="space-y-1 py-4 text-sm break-words">
                    <p>
                      <Sentence>{r.statements.content}</Sentence>
                    </p>
                    {r.reason && <p className="text-muted-foreground"><Sentence>{r.reason}</Sentence></p>}
                  </li>
                ))}
              </ul>
            </details>
          );
        }
        return (
          <section key={verdict} className="space-y-4">
            <div>
              <h3 className={cn("font-medium", color)}>
                {title} <span className="text-muted-foreground">{found.length}</span>
              </h3>
              <p className="text-sm text-muted-foreground">{help}</p>
            </div>
            <ul className="space-y-4">
              {found.map((r) => {
                const id = r.statement_id;
                const fix = details.fixes.find((f) => f.statement_id === id);
                const written = fix && ["ready", "opening", "opened"].includes(fix.status);
                const lastFile = details.fixes.find((f) => f.path)?.path;
                return (
                  <Alarm
                    key={id}
                    r={r}
                    here={id === sentence}
                    words={written ? fix.words : null}
                    against={check.title}
                    test={tests.find((t) => t.statement_id === id)}
                  >
                    {check.status === "ready" && (
                      <FixBox
                        fix={fix}
                        repos={details.pr_repos}
                        source={details.source}
                        lastFile={lastFile}
                        busy={busy}
                        suggest={() => test("fixes", { statement_id: id })}
                        approve={(fix, repo, path) =>
                          test(`fixes/${fix.id}/approve`, {
                            repo,
                            path,
                            new_text: fix.new_text,
                          })
                        }
                        reject={(fix) => test(`fixes/${fix.id}/reject`)}
                        readBack={(fix) => test(`fixes/${fix.id}/read-back`)}
                        dismiss={() => judge(id, true)}
                      />
                    )}
                  </Alarm>
                );
              })}
            </ul>
          </section>
        );
      })}
      {dismissed.length > 0 && (
        <section className="space-y-4">
          <div>
            <h3 className="font-medium">
              False alarms <span className="text-muted-foreground">{dismissed.length}</span>
            </h3>
            <p className="text-sm text-muted-foreground">
              You said that these are still right. Phantom does not ask about them again in this
              check.
            </p>
          </div>
          <ul className="divide-y pane px-6 sm:px-8">
            {dismissed.map((r) => (
              <li
                key={r.statement_id}
                className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-4 text-sm"
              >
                <p className="min-w-0 flex-1 basis-60 break-words">
                  <Sentence>{r.statements.content}</Sentence>
                </p>
                <button
                  onClick={() => judge(r.statement_id, false)}
                  disabled={busy}
                  className={button.text}
                >
                  Undo
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

export default function Checks({
  documentId,
  checks,
  order,
  ready,
  incomplete,
  hasOlderVersion,
  versionName,
  refresh,
}: {
  documentId: string;
  checks: Check[];
  order: string[];
  ready: boolean;
  incomplete: boolean;
  hasOlderVersion: boolean;
  versionName: (version: number) => string;
  refresh: () => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const asked = useSearchParams();
  const [chosen, setChosen] = useState(asked.get("check"));
  const [writing, setWriting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { ask, dialog } = useConfirm();

  const base = `${documentId}/checks`;
  const running = checks.some((c) => c.status === "working");
  const open = checks.find((c) => c.id === chosen) ?? checks[0];

  const act = useCallback(
    async (path: string, init: RequestInit) => {
      setBusy(true);
      setError(null);
      try {
        return (await call(path, init)) ?? {};
      } catch (e) {
        setError((e as Error).message);
        return null;
      } finally {
        await refresh();
        setBusy(false);
      }
    },
    [refresh]
  );

  const start = async (body: { title?: string; text?: string }) => {
    const started = await act(base, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!started) return;
    setChosen(started.id);
    setWriting(false);
    setTitle("");
    setText("");
  };

  const remove = async (check: Check) => {
    const sure = await ask({
      title: `Delete the check against ${check.title}?`,
      text: "Its alarms, tests and corrections go with it. This cannot be undone.",
      yes: "Delete it",
      danger: true,
    });
    if (sure) await act(`${base}/${check.id}`, { method: "DELETE" });
  };

  const blocked = busy || running || !ready;
  const asking = (writing || checks.length === 0) && ready;
  return (
    <div className="space-y-8">
      {dialog}
      {ready && incomplete && (
        <Notice kind="unsure">
          The list of statements is not complete, so a check now would miss some. Read the guide
          again first, under Statements.
        </Notice>
      )}
      <Notice>{error}</Notice>

      {asking && (
        <section className="pane space-y-6 p-6 sm:p-8">
          <div className="space-y-2">
            <h2 className={subtitle}>Check the guide against a change</h2>
            <p className="max-w-2xl text-sm leading-relaxed text-muted-foreground">
              Paste what a new release changed. Phantom checks every statement against it, also
              those whose own words never changed.
            </p>
          </div>
          <Field label="What changed">
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={20000}
              rows={6}
              placeholder="The release note, or a description in your own words"
              className={cn(input, "h-auto py-3 leading-relaxed")}
            />
          </Field>
          <Field label="Name of the release (optional)" className="max-w-xs">
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={60}
              placeholder="v2.0"
              className={input}
            />
          </Field>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => start({ title, text })}
              disabled={blocked || !text.trim()}
              className={button.main}
            >
              {running ? "Checking..." : busy ? "Starting..." : "Check the guide"}
            </button>
            {hasOlderVersion && (
              <button onClick={() => start({})} disabled={blocked} className={button.soft}>
                Use the guide&apos;s last edit
              </button>
            )}
            {checks.length > 0 && (
              <button onClick={() => setWriting(false)} className={button.soft}>
                Cancel
              </button>
            )}
          </div>
        </section>
      )}

      {open && (
        <div className="grid items-start gap-x-10 gap-y-8 grid-cols-[minmax(0,1fr)] lg:grid-cols-[minmax(0,1fr)_15rem]">
          <div className="min-w-0">
            <Results
              key={open.id}
              path={`${base}/${open.id}`}
              check={open}
              order={order}
              sentence={asked.get("sentence")}
            />
          </div>
          <aside className="space-y-4 max-lg:order-first lg:sticky lg:top-8">
            {!asking && ready && (
              <button onClick={() => setWriting(true)} disabled={running} className={cn(button.soft, "w-full")}>
                New check
              </button>
            )}
            <ul className="flex gap-1 max-lg:-mx-1 max-lg:overflow-x-auto max-lg:px-1 max-lg:py-1 lg:max-h-[70dvh] lg:flex-col lg:overflow-y-auto">
              {checks.map((c) => (
                <li key={c.id} className="max-lg:w-52 max-lg:shrink-0">
                  <button
                    onClick={() => setChosen(c.id)}
                    aria-pressed={c.id === open.id}
                    className={cn(
                      "block w-full rounded-2xl px-4 py-3 text-left text-sm",
                      c.id === open.id ? "bg-secondary" : "hover:bg-secondary/40"
                    )}
                  >
                    <span className="block truncate font-medium">{c.title}</span>
                    <span className="block truncate text-muted-foreground">
                      {c.status === "working" ? (
                        <span className="text-unsure">Checking...</span>
                      ) : c.status === "failed" ? (
                        <span className="text-wrong">Stopped early</span>
                      ) : (
                        `${versionName(c.version)}, ${day(c.created_at)}`
                      )}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            <div className="flex flex-wrap gap-x-4 gap-y-2 px-4">
              {open.status === "working" && (
                <button
                  onClick={() => act(`${base}/${open.id}/stop`, { method: "POST" })}
                  disabled={busy}
                  className={button.text}
                >
                  Stop
                </button>
              )}
              {open.status === "failed" && (
                <>
                  <p className="w-full text-sm break-words text-wrong">{open.note}</p>
                  <button
                    onClick={() => act(`${base}/${open.id}/continue`, { method: "POST" })}
                    disabled={busy || running}
                    className={button.text}
                  >
                    Continue
                  </button>
                </>
              )}
              <button onClick={() => remove(open)} disabled={busy} className={button.text}>
                Delete this check
              </button>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
