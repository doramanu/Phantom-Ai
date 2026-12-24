"use client";

import { useState } from "react";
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
  repo: string | null;
  path: string | null;
  pr_url: string | null;
};

const TESTED = {
  // Never green: in our measurements a test also passed for a nonsense sentence.
  passed: [
    "text-amber-700",
    "A release test passed, but it can miss mistakes in the new sentence. Read it carefully.",
  ],
  failed: ["text-red-700", "A release test could not confirm the new sentence. Read it carefully."],
  none: ["text-amber-700", "No release test checked this. Read it carefully."],
};

/** A suggested sentence under one alarm. Nothing is published without approval. */
export function FixBox({
  fix,
  repos,
  source,
  busy,
  suggest,
  approve,
  reject,
}: {
  fix?: Fix;
  repos: string[];
  source: { repo: string; path: string } | null;
  busy: boolean;
  suggest: () => void;
  approve: (fix: Fix, repo: string, path: string) => void;
  reject: (fix: Fix) => void;
}) {
  // Where the guide was fetched from, if it was and Phantom may write there.
  const home = repos.find((r) => r.toLowerCase() === source?.repo.toLowerCase());
  const [repo, setRepo] = useState(fix?.repo ?? home ?? "");
  const [path, setPath] = useState(fix?.path ?? (home && source?.path) ?? "");
  const link = "text-xs underline disabled:opacity-50";
  const input = "rounded border px-2 py-1 text-xs";
  const target = repo || repos[0] || "";

  if (fix?.status === "writing") {
    return <p className="text-xs text-gray-500">Writing and checking a fix...</p>;
  }
  if (fix?.status === "opened") {
    return (
      <p className="text-xs">
        <a href={fix.pr_url!} target="_blank" rel="noreferrer" className="underline">
          Draft pull request opened
        </a>
      </p>
    );
  }
  if (!fix || fix.status === "failed" || fix.status === "rejected") {
    return (
      <p className="text-xs">
        {fix?.status === "failed" && (
          <span className="text-amber-700">{fix.note}. </span>
        )}
        <button onClick={suggest} disabled={busy} className={link}>
          {fix ? "Suggest another fix" : "Suggest a fix"}
        </button>
      </p>
    );
  }
  const [color, tested] = TESTED[fix.test_outcome ?? "none"];
  const opening = fix.status === "opening";
  return (
    <div className="space-y-1 rounded border p-2 text-xs">
      <p className="break-words whitespace-pre-wrap">
        {fix.words ? <Words words={fix.words} /> : fix.new_text}
      </p>
      <p className={color}>{tested}</p>
      {fix.note && <p className="text-red-600">{fix.note}.</p>}
      {repos.length === 0 ? (
        <p className="text-amber-700">
          Pull requests are not set up for your account. Copy the text, or see
          GITHUB_PR_TOKEN and OWNER_EMAIL in the API settings.
        </p>
      ) : (
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const question = `Open a draft pull request in ${target} that changes this text in ${path.trim()}?`;
            if (window.confirm(question)) approve(fix, target, path.trim());
          }}
        >
          <select
            value={target}
            onChange={(e) => setRepo(e.target.value)}
            aria-label="Repository"
            className={input}
          >
            {repos.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
          <input
            value={path}
            onChange={(e) => setPath(e.target.value)}
            placeholder="File, e.g. docs/guide.md"
            aria-label="File path in the repository"
            maxLength={200}
            required
            className={`w-48 ${input}`}
          />
          <button
            disabled={busy}
            className="rounded border px-2 py-1 disabled:opacity-50"
          >
            {opening ? "Try opening again" : "Approve: open draft pull request"}
          </button>
        </form>
      )}
      <div className="flex gap-3">
        <button onClick={suggest} disabled={busy || opening} className={link}>
          Write it again
        </button>
        <button onClick={() => reject(fix)} disabled={busy || opening} className={link}>
          Reject
        </button>
      </div>
    </div>
  );
}
