"use client";

import { useState } from "react";
import PackageName from "@/components/PackageName";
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

/** What running the test showed, under one alarm. */
export function TestOutcome({ test }: { test: ReleaseTest }) {
  const { outcome, unclear_between: skipped } = test;
  return (
    <div className="text-xs">
      {outcome === null && <p className="text-muted-foreground">Test written, not run yet.</p>}
      {outcome === "changed" && (
        <p className="font-medium text-wrong">
          A test agrees: right in {test.last_true}, wrong in {test.first_wrong}.
          {!!skipped &&
            ` The ${skipped} releases in between gave no clear answer.`}
        </p>
      )}
      {outcome === "still_true" && (
        <p className="text-foreground">
          Maybe a false alarm: in a test, the newer release still behaved the old way.
        </p>
      )}
      {outcome === "inconclusive" && (
        <p className="text-muted-foreground">Tested, but without a clear answer.</p>
      )}
      {outcome === "untestable" && (
        <p className="text-muted-foreground">Phantom could not write a test for this.</p>
      )}
      {test.code && (
        <details>
          <summary className="cursor-pointer text-muted-foreground">Show the test</summary>
          {test.why && <p className="break-words">Result: {test.why}</p>}
          <pre className="overflow-x-auto rounded bg-muted p-2">{test.code}</pre>
        </details>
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
  start: (body: object) => void;
  resume: () => void;
}) {
  const [registry, setRegistry] = useState(registryOf(run?.package ?? ""));
  const [name, setName] = useState(plainName(run?.package ?? ""));
  const [before, setBefore] = useState(run?.old_release ?? "");
  const [after, setAfter] = useState(run?.new_release ?? "");
  const working = run?.status === "working";
  const confirmed = tests.filter((t) => t.outcome === "changed").length;
  const input = "rounded border px-2 py-1 text-sm";
  const button = "rounded border px-3 py-1 text-sm disabled:opacity-50";

  return (
    <div className="space-y-2 rounded border p-3">
      <h3 className="text-sm font-medium">Since which release?</h3>
      <p className="text-xs text-muted-foreground">
        For Python and JavaScript packages. Phantom writes a small test for each alarm,
        runs it on old and new releases, and finds the first one where the claim is wrong. Takes
        a few minutes.
      </p>
      {!available && (
        <p className="text-xs text-unsure">
          Running tests is not set up yet. It needs a GitHub token in the API settings.
        </p>
      )}
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          start({
            package: fullName(registry, name),
            old_release: before.trim(),
            new_release: after.trim(),
          });
        }}
      >
        <PackageName
          registry={registry}
          setRegistry={setRegistry}
          name={name}
          setName={setName}
          label="Package"
        />
        <input
          value={before}
          onChange={(e) => setBefore(e.target.value)}
          placeholder="Guide was right in"
          aria-label="Release in which the guide was right"
          maxLength={40}
          required
          className={`w-40 ${input}`}
        />
        <input
          value={after}
          onChange={(e) => setAfter(e.target.value)}
          placeholder="Newest to test"
          aria-label="Newest release to test"
          maxLength={40}
          required
          className={`w-36 ${input}`}
        />
        <button disabled={busy || working || !available} className={button}>
          {working ? "Testing..." : `Test ${alarms} ${alarms === 1 ? "alarm" : "alarms"}`}
        </button>
      </form>
      {working && (
        <p className="text-xs text-muted-foreground">
          {tests.length < alarms
            ? `Writing tests: ${tests.length} of ${alarms}.`
            : "Running the tests on GitHub's computers."}
        </p>
      )}
      {run?.status === "ready" && (
        <p className="text-xs text-muted-foreground">
          {plainName(run.package)} {run.old_release} to {run.new_release}: {confirmed} of{" "}
          {tests.length} confirmed by a test.
        </p>
      )}
      {run?.status === "failed" && (
        <p className="text-xs text-unsure">
          {run.note}{" "}
          <button onClick={resume} disabled={busy} className="underline">
            Continue
          </button>
        </p>
      )}
    </div>
  );
}
