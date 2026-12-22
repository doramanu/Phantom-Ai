"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import Sidebar from "@/components/Sidebar";
import { call } from "./api";
import Checks, { type Check } from "./Checks";
import Watch from "./Watch";

type Doc = {
  filename: string;
  status: string;
  current_version: number;
  statements_status: "working" | "ready" | "failed" | null;
  statements_note: string | null;
  statements_followed: number | null;
};

type Version = {
  id: string;
  version: number;
  label: string | null;
  filename: string;
  status: "processing" | "ready" | "failed";
  error: string | null;
  created_at: string;
};

type Statement = {
  id: string;
  content: string;
  cited: string;
  page: number | null;
  first_version: number;
  last_version: number;
};

type Detail = {
  document: Doc;
  versions: Version[];
  statements: Statement[];
  checks: Check[];
};

type Change = {
  kind: "edited" | "added" | "removed";
  before: string | null;
  after: string | null;
  page: number | null;
  words?: { op: "same" | "removed" | "added"; text: string }[];
};

type Changes = {
  from_version: number;
  to_version: number;
  unchanged: number;
  total: number;
  changes: Change[];
};

const KIND = {
  edited: { label: "Edited", color: "border-amber-400" },
  added: { label: "Added", color: "border-green-500" },
  removed: { label: "Removed", color: "border-red-400" },
};

function ChangeCard({ change }: { change: Change }) {
  const { label, color } = KIND[change.kind];
  return (
    <li className={`border-l-4 ${color} pl-3`}>
      <p className="text-xs text-gray-500">
        {label}
        {change.page !== null && `, page ${change.page}`}
      </p>
      <p className="text-sm break-words whitespace-pre-wrap">
        {change.words
          ? change.words.map((w, i) =>
              w.op === "same" ? (
                <span key={i}>{w.text}</span>
              ) : w.op === "added" ? (
                <ins key={i} className="bg-green-100 no-underline">
                  {w.text}
                </ins>
              ) : (
                <del key={i} className="bg-red-100">
                  {w.text}
                </del>
              )
            )
          : (change.after ?? change.before)}
      </p>
    </li>
  );
}

function StatementCard({ s, note }: { s: Statement; note?: string }) {
  return (
    <li className="border-t py-2 text-sm">
      <p>{s.content}</p>
      <p className="text-xs break-words text-gray-500">
        Source{s.page !== null && `, page ${s.page}`}: &ldquo;{s.cited}&rdquo;
      </p>
      {note && <p className="text-xs text-amber-700">{note}</p>}
    </li>
  );
}

export default function DocumentPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const { user, loading } = useAuth();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [changes, setChanges] = useState<Changes | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [changesError, setChangesError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      setDetail(await call(documentId));
    } catch (error) {
      setMessage((error as Error).message);
    }
  }, [documentId]);

  useEffect(() => {
    if (!user) return;
    // Deferred so state is not set synchronously inside the effect body.
    const timer = setTimeout(refresh, 0);
    return () => clearTimeout(timer);
  }, [user, refresh]);

  const doc = detail?.document;
  const uploading =
    detail?.versions.some((v) => v.status === "processing") ?? false;
  const reading = doc?.statements_status === "working";
  const checking = detail?.checks.some((c) => c.status === "working") ?? false;
  useEffect(() => {
    if (!uploading && !reading && !checking) return;
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [uploading, reading, checking, refresh]);

  // Show the newest changes unless the user picked another version.
  const current = doc?.current_version ?? 1;
  const shown = chosen ?? current;
  useEffect(() => {
    if (!user || shown < 2) return;
    let active = true;
    call(`${documentId}/changes?version=${shown}`).then(
      (body) => {
        if (!active) return;
        setChanges(body);
        setChangesError(null);
      },
      (error: Error) => {
        if (!active) return;
        setChanges(null);
        setChangesError(error.message);
      }
    );
    return () => {
      active = false;
    };
  }, [user, documentId, shown]);

  const act = async (path: string, body?: FormData) => {
    setBusy(true);
    setMessage(null);
    try {
      await call(`${documentId}/${path}`, { method: "POST", body });
      return true;
    } catch (error) {
      setMessage((error as Error).message);
      return false;
    } finally {
      setBusy(false);
      await refresh();
    }
  };

  const upload = async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    form.append("label", label);
    if (await act("versions", form)) {
      setLabel("");
      setChosen(null);
    }
    if (fileInput.current) fileInput.current.value = "";
  };

  if (loading) return <main className="p-8">Loading...</main>;
  if (!user) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p>
          Please <a href="/login" className="underline">log in</a>.
        </p>
      </main>
    );
  }

  const versions = detail?.versions ?? [];
  const name = (number: number) => {
    const found = versions.find((v) => v.version === number);
    return found?.label ?? `version ${number}`;
  };
  // The first saved version in which a statement's source text was gone.
  const lostIn = (s: Statement) =>
    Math.min(
      ...versions
        .filter((v) => v.status === "ready" && v.version > s.last_version)
        .map((v) => v.version)
    );
  // Until the sources were looked up in the current version, nothing is "changed".
  const followed = doc?.statements_followed ?? 1;
  const lost = detail?.statements.filter((s) => s.last_version < followed) ?? [];
  const kept = detail?.statements.filter((s) => s.last_version >= followed) ?? [];

  return (
    <div className="flex h-screen">
      <Sidebar />

      <main className="min-w-0 flex-1 overflow-y-auto">
        <header className="border-b p-4">
          <Link href="/documents" className="text-sm text-gray-500 underline">
            All documents
          </Link>
          <h1 className="text-xl font-bold break-words">
            {doc?.filename ?? "Document"}
          </h1>
          {doc && <p className="text-sm text-gray-500">Now on {name(current)}</p>}
        </header>

        <div className="max-w-4xl space-y-8 p-4">
          {message && (
            <p role="alert" className="text-red-600">
              {message}
            </p>
          )}
          {!detail && !message && <p className="text-gray-400">Loading...</p>}

          {doc && (
            <>
              <section className="space-y-2">
                <h2 className="font-bold">Versions</h2>
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <input
                    value={label}
                    onChange={(e) => setLabel(e.target.value)}
                    maxLength={60}
                    placeholder="Release, e.g. v1.5 (optional)"
                    aria-label="Release name"
                    className="w-60 rounded border px-2 py-1"
                  />
                  <input
                    ref={fileInput}
                    type="file"
                    accept=".pdf,.docx,.txt,.md"
                    disabled={busy || uploading}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) upload(file);
                    }}
                    aria-label="Upload a new version"
                  />
                </div>
                <ul className="text-sm">
                  {versions.map((v) => (
                    <li key={v.id} className="flex flex-wrap gap-x-3 border-t py-1">
                      <span className="font-medium">{name(v.version)}</span>
                      <span className="text-gray-500">
                        {new Date(v.created_at).toLocaleDateString()}
                      </span>
                      {v.version === current && <span>current</span>}
                      {v.status === "processing" && (
                        <span className="text-amber-600">processing</span>
                      )}
                      {v.status === "failed" && (
                        <span className="text-red-600">failed: {v.error}</span>
                      )}
                      {v.status === "ready" && v.version > 1 && (
                        <button
                          onClick={() => setChosen(v.version)}
                          aria-pressed={v.version === shown}
                          className={`underline ${v.version === shown ? "font-bold" : "text-gray-600"}`}
                        >
                          What changed
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              </section>

              <section className="space-y-3">
                <h2 className="font-bold">What changed</h2>
                {shown < 2 && (
                  <p className="text-sm text-gray-500">
                    Upload a newer version to see what changed.
                  </p>
                )}
                {shown >= 2 && changesError && (
                  <p className="text-sm text-gray-500">{changesError}</p>
                )}
                {shown >= 2 && changes?.to_version === shown && (
                  <>
                    <p className="text-sm text-gray-500">
                      From {name(changes.from_version)} to{" "}
                      {name(changes.to_version)}: {changes.total} changed,{" "}
                      {changes.unchanged} the same.
                      {changes.changes.length < changes.total &&
                        ` Showing the first ${changes.changes.length}.`}
                    </p>
                    <ul className="space-y-3">
                      {changes.changes.map((c, i) => (
                        <ChangeCard key={i} change={c} />
                      ))}
                    </ul>
                  </>
                )}
              </section>

              <Checks
                documentId={documentId}
                checks={detail.checks}
                ready={kept.length > 0 && followed === current && !reading}
                incomplete={doc.statements_note !== null}
                hasOlderVersion={versions.some(
                  (v) => v.status === "ready" && v.version < current
                )}
                versionName={name}
                refresh={refresh}
              />

              <Watch documentId={documentId} />

              <section className="space-y-2">
                <h2 className="font-bold">Statements</h2>
                <p className="text-sm text-gray-500">
                  What this guide claims, each with the text it came from.
                </p>
                <button
                  onClick={() => act("statements")}
                  disabled={busy || reading || uploading || doc.status !== "ready"}
                  className="rounded border px-3 py-1 text-sm disabled:opacity-50"
                >
                  {reading
                    ? "Reading the guide..."
                    : doc.statements_status
                      ? "Update statements"
                      : "Find statements"}
                </button>
                {doc.statements_note && (
                  <p className="text-sm text-amber-700">{doc.statements_note}</p>
                )}
                {doc.statements_status === "ready" &&
                  !doc.statements_note &&
                  detail.statements.length === 0 && (
                    <p className="text-sm text-gray-500">No statements found.</p>
                  )}

                {detail.statements.length > 0 && followed < current && (
                  <p className="text-sm text-amber-700">
                    Not compared with {name(current)} yet.
                  </p>
                )}
                {lost.length > 0 && (
                  <>
                    <h3 className="pt-2 text-sm font-medium">
                      Source text changed ({lost.length})
                    </h3>
                    <p className="text-xs text-gray-500">
                      These may be out of date: the words they came from are gone or edited.
                    </p>
                    <ul>
                      {lost.map((s) => (
                        <StatementCard
                          key={s.id}
                          s={s}
                          note={`This text is gone or edited in ${name(lostIn(s))}`}
                        />
                      ))}
                    </ul>
                  </>
                )}
                {kept.length > 0 && (
                  <>
                    <h3 className="pt-2 text-sm font-medium">
                      Source text still there ({kept.length})
                    </h3>
                    <ul>
                      {kept.map((s) => (
                        <StatementCard key={s.id} s={s} />
                      ))}
                    </ul>
                  </>
                )}
              </section>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
