"use client";

import { ArrowUpRight } from "lucide-react";
import { useState } from "react";
import { button, Field, input, Loading, Notice, useConfirm } from "@/components/kit";
import { cn } from "@/lib/utils";
import { Words, type Word } from "./Words";

export type Fix = {
  id: string;
  statement_id: string;
  old_text: string;
  new_text: string | null;
  words: Word[] | null;
  status: "writing" | "ready" | "rejected" | "opening" | "opened" | "failed";
  note: string | null;
  test_outcome: "passed" | "failed" | "none" | null;
  /** The alarm stands, but a person should write the correction. */
  needs_rewrite: boolean;
  repo: string | null;
  path: string | null;
  pr_url: string | null;
  /** What Phantom saw when it read the pull request back. */
  arrived: "right" | "wrong" | "merged" | "closed" | "unread" | null;
};

const ARRIVED = {
  right: "Phantom read it back: only the text you approved is changed. Waiting for your review.",
  merged: "It was merged.",
  closed: "It was closed without merging, so the guide is still wrong.",
  unread: "Phantom has not read it back yet.",
};

// Never green: in our measurements a test also passed for a nonsense sentence.
const TESTED = {
  passed: "A release test passed, but it can miss mistakes in the new sentence.",
  failed: "A release test could not confirm the new sentence.",
  none: "No release test checked the new sentence.",
};

/** A suggested sentence under one alarm. Nothing is published without approval. */
export function FixBox({
  fix,
  repos,
  source,
  lastFile,
  busy,
  suggest,
  approve,
  reject,
  readBack,
  dismiss,
}: {
  fix?: Fix;
  repos: string[];
  source: { repo: string; path: string } | null;
  /** The file that another correction of this guide was opened for. */
  lastFile?: string | null;
  busy: boolean;
  suggest: () => Promise<unknown>;
  approve: (fix: Fix, repo: string, path: string) => void;
  reject: (fix: Fix) => void;
  readBack: (fix: Fix) => void;
  /** The user says that the alarm was false. */
  dismiss: () => void;
}) {
  // Where the guide was fetched from, if it was and Phantom may write there.
  const home = repos.find((r) => r.toLowerCase() === source?.repo.toLowerCase());
  const [repo, setRepo] = useState(fix?.repo ?? home ?? "");
  const [path, setPath] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [starting, setStarting] = useState(false);
  const { ask, dialog } = useConfirm();
  const target = repo || repos[0] || "";
  const place = path ?? fix?.path ?? (home && source?.path) ?? lastFile ?? "";
  const write = async () => {
    setStarting(true);
    await suggest();
    setStarting(false);
  };
  const falseAlarm = (
    <button onClick={dismiss} disabled={busy} className={button.text}>
      False alarm
    </button>
  );
  const row = "flex flex-wrap items-center gap-x-4 gap-y-3 border-t pt-6";

  if (fix?.status === "writing") {
    return (
      <div className={row}>
        <Loading>Writing and checking a correction...</Loading>
      </div>
    );
  }
  if (fix?.status === "opened") {
    const arrived = fix.arrived ?? "unread";
    return (
      <div className="space-y-4 border-t pt-6">
        {arrived === "wrong" ? (
          <Notice>Do not merge this pull request. {fix.note}.</Notice>
        ) : (
          <p className="text-sm text-muted-foreground">{ARRIVED[arrived]}</p>
        )}
        <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
          <a href={fix.pr_url!} target="_blank" rel="noreferrer" className={button.soft}>
            See the pull request
            <ArrowUpRight className="size-4" aria-hidden />
          </a>
          {repos.length > 0 && arrived !== "merged" && (
            <button onClick={() => readBack(fix)} disabled={busy} className={button.text}>
              {arrived === "unread" ? "Read it back now" : "Read it back again"}
            </button>
          )}
          {arrived === "closed" && (
            <button onClick={write} disabled={busy} className={button.text}>
              {starting ? "Starting..." : "Write another correction"}
            </button>
          )}
          {arrived === "closed" && falseAlarm}
        </div>
      </div>
    );
  }
  if (!fix || fix.status === "failed" || fix.status === "rejected") {
    return (
      <div className={row}>
        <button onClick={write} disabled={busy} className={button.soft}>
          {starting ? "Starting..." : fix ? "Write another correction" : "Write a correction"}
        </button>
        {falseAlarm}
        {fix?.status === "failed" && (
          <p className="w-full text-sm text-unsure">
            {fix.needs_rewrite && (
              <strong className="font-semibold">Needs a rewrite by you. </strong>
            )}
            {fix.note}.
            {fix.needs_rewrite && " The statement is still wrong: the proof is above."}
          </p>
        )}
      </div>
    );
  }

  const opening = fix.status === "opening";
  const file = place.trim();
  const open = async () => {
    const sure = await ask({
      title: "Open a draft pull request?",
      text: (
        <>
          <p>
            In <span className="text-foreground">{target}</span>, it changes this passage of{" "}
            <span className="text-foreground">{file}</span>:
          </p>
          <p className="max-h-60 overflow-y-auto whitespace-pre-wrap">
            {fix.words ? <Words words={fix.words} /> : fix.new_text}
          </p>
          <p>Nothing is merged. You can still close it on GitHub.</p>
        </>
      ),
      yes: "Open it",
    });
    if (sure) approve(fix, target, file);
  };
  return (
    <div className="space-y-5 border-t pt-6">
      {dialog}
      {!fix.words && <p className="leading-relaxed whitespace-pre-wrap text-fix">{fix.new_text}</p>}
      <p className="text-sm text-unsure">
        {fix.needs_rewrite && (
          <strong className="font-semibold">Only a draft, needs a rewrite by you. </strong>
        )}
        {TESTED[fix.test_outcome ?? "none"]} Read it carefully.
      </p>
      <Notice>{fix.note && `${fix.note}.`}</Notice>
      {repos.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Pull requests are not set up for your account (GITHUB_PR_TOKEN and OWNER_EMAIL in the
          API settings), so copy the text into your guide.
        </p>
      ) : (
        <form
          className="grid items-end gap-3 sm:grid-cols-[1fr_1.4fr_auto]"
          onSubmit={(e) => {
            e.preventDefault();
            open();
          }}
        >
          <Field label="Repository">
            <select value={target} onChange={(e) => setRepo(e.target.value)} className={input}>
              {repos.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </Field>
          <Field label="File">
            <input
              value={place}
              onChange={(e) => setPath(e.target.value)}
              placeholder="docs/guide.md"
              maxLength={200}
              required
              className={input}
            />
          </Field>
          <button disabled={busy} className={cn(button.main, "h-11")}>
            {opening ? "Try opening it again" : "Approve"}
          </button>
        </form>
      )}
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        <button
          onClick={() =>
            navigator.clipboard.writeText(fix.new_text ?? "").then(() => setCopied(true))
          }
          className={repos.length === 0 ? button.main : button.text}
        >
          {copied ? "Copied" : "Copy the new text"}
        </button>
        <button onClick={write} disabled={busy || opening} className={button.text}>
          {starting ? "Starting..." : "Write it again"}
        </button>
        <button onClick={() => reject(fix)} disabled={busy || opening} className={button.text}>
          Reject the text
        </button>
        {!opening && falseAlarm}
      </div>
    </div>
  );
}
