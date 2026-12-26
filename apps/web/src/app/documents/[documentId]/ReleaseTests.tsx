"use client";

import { useState } from "react";
import { Releases } from "@/components/GuideLine";
import { button, Field, Fold, input, Loading, many, Notice } from "@/components/kit";
import PackageName from "@/components/PackageName";
import ReleaseLine from "@/components/ReleaseLine";
import { fullName, plainName, registryOf } from "@/lib/packages";

export type ReleaseRun = {
  package: string;
  old_release: string;
  new_release: string;
  status: "working" | "ready" | "failed";
  note: string | null;
};

export type ReleaseTest = {
  statement_id: string;
  code: string | null;
  outcome: "changed" | "still_true" | "inconclusive" | "untestable" | null;
  last_true: string | null;
  first_wrong: string | null;
  unclear_between: number | null;
  why: string | null;
};

const WITHOUT_ANSWER = {
  still_true: "Maybe a false alarm: in a test, the newer release still behaved the old way.",
  inconclusive: "Tested, but without a clear answer.",
  untestable: "Phantom could not write a test for this.",
};

/** What running the test showed, under one alarm. */
export function TestOutcome({ test }: { test: ReleaseTest }) {
  const { outcome, unclear_between: skipped } = test;
  return (
    <div className="space-y-3 text-sm">
      {outcome === "changed" ? (
        <ReleaseLine test={{ ...test, outcome }} />
      ) : (
        <p className="text-muted-foreground">
          {outcome ? WITHOUT_ANSWER[outcome] : "The test is written, but did not run yet."}
        </p>
      )}
      {outcome === "changed" && !!skipped && (
        <p className="text-muted-foreground">
          {skipped === 1 ? "One release" : `${skipped} releases`} in between gave no clear answer.
        </p>
      )}
      {test.code && (
        <Fold title="Show the test">
          {test.why && <p className="mb-3 break-words">Result: {test.why}</p>}
          <pre className="overflow-x-auto rounded-2xl border bg-background p-4 font-mono text-[13px] leading-relaxed">
            {test.code}
          </pre>
        </Fold>
      )}
    </div>
  );
}

/** Asks for the package and the two releases, and shows how the run is going. */
export function ReleaseForm({
  run,
  tests,
  alarms,
  available,
  busy,
  start,
  resume,
}: {
  run: ReleaseRun | null;
  tests: ReleaseTest[];
  alarms: number;
  available: boolean;
  busy: boolean;
  start: (body: object) => Promise<unknown>;
  resume: () => Promise<unknown>;
}) {
  const [registry, setRegistry] = useState(registryOf(run?.package ?? ""));
  const [name, setName] = useState(plainName(run?.package ?? ""));
  const [before, setBefore] = useState(run?.old_release ?? "");
  const [after, setAfter] = useState(run?.new_release ?? "");
  const [asking, setAsking] = useState(false);
  const [starting, setStarting] = useState(false);

  const begin = async (work: Promise<unknown>) => {
    setStarting(true);
    await work;
    setStarting(false);
  };
  const working = run?.status === "working";
  const confirmed = tests.filter((t) => t.outcome === "changed").length;
  return (
    <section className="space-y-5 border-y py-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="max-w-xl space-y-1">
          <h3 className="font-medium">Since which release?</h3>
          {run?.status === "ready" ? (
            <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
              <span className="font-mono">{plainName(run.package)}</span>
              <Releases from={run.old_release} to={run.new_release} />
              <span className="text-muted-foreground">
                {confirmed} of {tests.length} confirmed by a test
              </span>
            </p>
          ) : (
            <p className="text-sm leading-relaxed text-muted-foreground">
              Phantom writes a small test for each alarm and runs it on old and new releases, to
              find the first one where the sentence is wrong. It takes a few minutes.
            </p>
          )}
        </div>
        {available && !working && !asking && (
          <button onClick={() => setAsking(true)} disabled={busy} className={button.soft}>
            {starting ? "Starting..." : run ? "Test again" : `Test ${many(alarms, "alarm")}`}
          </button>
        )}
      </div>
      {!available ? (
        <Notice kind="unsure">
          Running tests is not set up yet. It needs a GitHub token in the API settings.
        </Notice>
      ) : working ? (
        <Loading>
          {tests.length < alarms
            ? `Writing the tests, ${tests.length} of ${alarms}...`
            : "Running the tests on GitHub's computers..."}
        </Loading>
      ) : (
        asking && <form
          className="space-y-5"
          onSubmit={(e) => {
            e.preventDefault();
            setAsking(false);
            begin(
              start({
                package: fullName(registry, name),
                old_release: before.trim(),
                new_release: after.trim(),
              })
            );
          }}
        >
          <PackageName
            registry={registry}
            setRegistry={setRegistry}
            name={name}
            setName={setName}
          >
            <Field label="The guide was right in">
              <input
                value={before}
                onChange={(e) => setBefore(e.target.value)}
                placeholder="0.19.0"
                maxLength={40}
                required
                className={input}
              />
            </Field>
            <Field label="Newest release to test">
              <input
                value={after}
                onChange={(e) => setAfter(e.target.value)}
                placeholder="0.28.0"
                maxLength={40}
                required
                className={input}
              />
            </Field>
          </PackageName>
          <div className="flex gap-2">
            <button disabled={busy} className={button.main}>
              Start the tests
            </button>
            <button type="button" onClick={() => setAsking(false)} className={button.soft}>
              Cancel
            </button>
          </div>
        </form>
      )}
      {run?.status === "failed" && (
        <div className="space-y-3">
          <Notice kind="unsure">{run.note ?? "The tests stopped early."}</Notice>
          <button onClick={() => begin(resume())} disabled={busy} className={button.soft}>
            {starting ? "Starting..." : "Continue"}
          </button>
        </div>
      )}
    </section>
  );
}
