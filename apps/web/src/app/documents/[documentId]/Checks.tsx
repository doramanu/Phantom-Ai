"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { call } from "./api";
import { FixBox, type Fix } from "./FixBox";
import {
  ReleaseForm,
  TestOutcome,
  type ReleaseRun,
  type ReleaseTest,
} from "./ReleaseTests";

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
    title: "Now wrong",
    help: "The change contradicts these. Each one shows the words that prove it.",
    color: "border-wrong",
  },
  {
    verdict: "unsure",
    title: "Needs a look",
    help: "The change touches these, but Phantom could not settle them.",
    color: "border-unsure",
  },
  {
    verdict: "true",
    title: "No problem found",
    help: "Phantom saw nothing in the change against these. It can miss things.",
    color: "border-input",
  },
] as const;

function ResultCard({
  r,
  color,
  here,
  test,
  children,
}: {
  r: Result;
  color: string;
  here: boolean;
  test?: ReleaseTest;
  children?: React.ReactNode;
}) {
  const { content, cited, page } = r.statements;
  const card = useRef<HTMLLIElement>(null);
  // The sentence that a link from the home page or the voice page is about.
  useEffect(() => {
    if (here) card.current?.scrollIntoView({ block: "center" });
  }, [here]);
  return (
    <li
      ref={card}
      className={`border-l-4 ${color} space-y-1 pl-3 text-sm break-words ${here ? "bg-muted py-3" : ""}`}
    >
      <p className="font-medium">{content}</p>
      <p className="text-xs text-muted-foreground">
        The guide says{page !== null && ` (page ${page})`}: &ldquo;{cited}&rdquo;
      </p>
      {r.quote && (
        <p className="text-xs">The change says: &ldquo;{r.quote}&rdquo;</p>
      )}
      {r.reason && <p className="text-xs text-muted-foreground">Why: {r.reason}</p>}
      {test && <TestOutcome test={test} />}
      {children}
    </li>
  );
}

function Results({
  path,
  check,
  sentence,
}: {
  path: string;
  check: Check;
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

  const test = async (action: string, body?: object) => {
    setBusy(true);
    try {
      await call(`${path}/${action}`, {
        method: "POST",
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

  if (!details) {
    return (
      <p className={`text-sm ${error ? "text-wrong" : "text-muted-foreground"}`}>
        {error ?? "Loading..."}
      </p>
    );
  }
  const {
    results,
    release_run: run,
    release_tests: tests,
    alarms_to_test: alarms,
  } = details;
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">
        {results.length} statements checked{checking ? " so far" : ""}.
      </p>
      {error && (
        <p role="alert" className="text-sm text-wrong">
          {error}
        </p>
      )}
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
        const found = results.filter((r) => r.verdict === verdict);
        if (found.length === 0) return null;
        return (
          <details key={verdict} open={verdict !== "true"}>
            <summary className="cursor-pointer text-sm font-medium">
              {title} ({found.length})
            </summary>
            <p className="py-1 text-xs text-muted-foreground">{help}</p>
            <ul className="space-y-3">
              {found.map((r) => {
                const id = r.statement_id;
                return (
                  <ResultCard
                    key={id}
                    r={r}
                    color={color}
                    here={id === sentence}
                    test={tests.find((t) => t.statement_id === id)}
                  >
                    {verdict !== "true" && check.status === "ready" && (
                      <FixBox
                        fix={details.fixes.find((f) => f.statement_id === id)}
                        repos={details.pr_repos}
                        source={details.source}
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
                      />
                    )}
                  </ResultCard>
                );
              })}
            </ul>
          </details>
        );
      })}
    </div>
  );
}

export default function Checks({
  documentId,
  checks,
  ready,
  incomplete,
  hasOlderVersion,
  versionName,
  refresh,
}: {
  documentId: string;
  checks: Check[];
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
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
    setTitle("");
    setText("");
  };

  const blocked = busy || running || !ready;
  const button = "rounded border px-3 py-1 text-sm disabled:opacity-50";

  return (
    <section className="space-y-3">
      <h2 className="font-bold">Check against a change</h2>
      <p className="text-sm text-muted-foreground">
        Paste what a new release changed. Phantom checks every statement below
        against it, also those whose own text never changed.
      </p>
      {!ready && (
        <p className="text-sm text-unsure">
          Find or update the statements below first.
        </p>
      )}
      {ready && incomplete && (
        <p className="text-sm text-unsure">
          The list of statements is not complete, so a check now would miss some.
          Update the statements below first.
        </p>
      )}
      <div className="space-y-2">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          maxLength={60}
          placeholder="Release, e.g. v2.0 (optional)"
          aria-label="Name of the change"
          className="w-60 rounded border px-2 py-1 text-sm"
        />
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={20000}
          rows={5}
          placeholder="Release note or description of the change"
          aria-label="Release note"
          className="block w-full rounded border p-2 text-sm"
        />
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => start({ title, text })}
            disabled={blocked || !text.trim()}
            className={button}
          >
            {running ? "Checking..." : "Check the guide"}
          </button>
          {hasOlderVersion && (
            <button
              onClick={() => start({})}
              disabled={blocked}
              className={button}
            >
              Use this guide&apos;s last edit instead
            </button>
          )}
        </div>
      </div>
      {error && (
        <p role="alert" className="text-sm text-wrong">
          {error}
        </p>
      )}

      {checks.length > 0 && (
        <ul className="text-sm">
          {checks.map((c) => (
            <li key={c.id} className="flex flex-wrap gap-x-3 border-t py-1">
              <button
                onClick={() => setChosen(c.id)}
                aria-pressed={c.id === open?.id}
                className={`underline ${c.id === open?.id ? "font-bold" : ""}`}
              >
                {c.title}
              </button>
              <span className="text-muted-foreground">
                {versionName(c.version)},{" "}
                {new Date(c.created_at).toLocaleDateString()}
              </span>
              {c.status !== "ready" && (
                <span className="text-unsure">
                  {c.status === "working" ? "checking" : c.note}
                </span>
              )}
              {c.status === "failed" && (
                <button
                  onClick={() => act(`${base}/${c.id}/continue`, { method: "POST" })}
                  disabled={busy || running}
                  className="underline disabled:opacity-50"
                >
                  Continue
                </button>
              )}
              <button
                onClick={() => {
                  if (window.confirm(`Delete the check "${c.title}"?`))
                    act(`${base}/${c.id}`, { method: "DELETE" });
                }}
                disabled={busy}
                className="text-muted-foreground underline disabled:opacity-50"
              >
                Delete
              </button>
            </li>
          ))}
        </ul>
      )}
      {open && (
        <Results
          key={open.id}
          path={`${base}/${open.id}`}
          check={open}
          sentence={asked.get("sentence")}
        />
      )}
    </section>
  );
}
