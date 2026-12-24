"use client";

import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";
import {
  button,
  day,
  DropFile,
  Field,
  input,
  Loading,
  many,
  Notice,
  Page,
  subtitle,
  Tabs,
} from "@/components/kit";
import Sentence, { Example, isExample } from "@/components/Sentence";
import { cn } from "@/lib/utils";
import { call } from "./api";
import Checks, { type Check } from "./Checks";
import Watch from "./Watch";
import { Words, type Word } from "./Words";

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
  words?: Word[];
};

type Changes = {
  from_version: number;
  to_version: number;
  unchanged: number;
  total: number;
  changes: Change[];
};

type View = "check" | "statements" | "versions" | "watch";

const KIND = {
  edited: { label: "Edited", color: "bg-unsure" },
  added: { label: "Added", color: "bg-fix" },
  removed: { label: "Removed", color: "bg-wrong" },
};

function ChangeCard({ change }: { change: Change }) {
  const { label, color } = KIND[change.kind];
  return (
    <li className="space-y-2 py-6">
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <span aria-hidden className={cn("size-2 rounded-full", color)} />
        {label}
        {change.page !== null && `, page ${change.page}`}
      </p>
      <p className="max-w-3xl leading-relaxed break-words whitespace-pre-wrap">
        {change.words ? <Words words={change.words} /> : <Sentence>{change.after ?? change.before ?? ""}</Sentence>}
      </p>
    </li>
  );
}

function StatementList({
  title,
  help,
  list,
  note,
}: {
  title: string;
  help?: string;
  list: Statement[];
  note?: (s: Statement) => string;
}) {
  if (list.length === 0) return null;
  return (
    <section className="space-y-4">
      <div>
        <h2 className={subtitle}>{title}</h2>
        {help && <p className="mt-1 text-sm text-muted-foreground">{help}</p>}
      </div>
      <ul className="pane divide-y px-6 sm:px-8">
        {list.map((s) => (
          <li key={s.id} className="space-y-1.5 py-5 break-words">
            {isExample(s.content) ? (
              <>
                <p className="font-medium">Code example</p>
                <p className="text-muted-foreground">
                  <Example>{s.cited}</Example>
                </p>
              </>
            ) : (
              <>
                <p className="font-medium">
                  <Sentence>{s.content}</Sentence>
                </p>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  &ldquo;<Sentence>{s.cited}</Sentence>&rdquo;
                  {s.page !== null && ` (page ${s.page})`}
                </p>
              </>
            )}
            {note && <p className="text-sm text-unsure">{note(s)}</p>}
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function DocumentPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const { user } = useAuth();
  const [detail, setDetail] = useState<Detail | null>(null);
  const [changes, setChanges] = useState<Changes | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [changesError, setChangesError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const [view, setView] = useState<View>("check");

  const refresh = useCallback(async () => {
    try {
      setDetail(await call(documentId));
      setLoadError(null);
    } catch (error) {
      setLoadError((error as Error).message);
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
  };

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

  const statements = detail?.statements ?? [];
  const readable = !busy && !reading && !uploading && doc?.status === "ready";
  const ready = kept.length > 0 && followed === current && !reading;
  const readButton = (look: string) => (
    <button onClick={() => act("statements")} disabled={!readable} className={look}>
      {reading ? "Reading the guide..." : doc?.statements_status ? "Read it again" : "Read the guide"}
    </button>
  );

  return (
    <AppShell>
      <Page
        title={doc?.filename ?? "Guide"}
        intro={
          doc &&
          [name(current), statements.length > 0 && many(statements.length, "statement")]
            .filter(Boolean)
            .join(", ")
        }
        back={{ href: "/documents", label: "All guides" }}
      >
        {(message || loadError) && (
          <div className="mb-8 space-y-2">
            <Notice>{message}</Notice>
            <Notice>{loadError}</Notice>
          </div>
        )}
        {!detail && !loadError && <Loading>Opening the guide...</Loading>}

        {doc && (
          <>
            <div className="mb-8 border-b pb-3">
              <Tabs<View>
                label="Parts of this guide"
                value={view}
                choose={setView}
                options={[
                  { value: "check", label: "Checks", count: detail.checks.length },
                  { value: "statements", label: "Statements", count: statements.length },
                  { value: "versions", label: "Versions", count: versions.length },
                  { value: "watch", label: "Watch" },
                ]}
              />
            </div>

            <div hidden={view !== "check"} className="space-y-8">
              {!ready && (
                <section className="pane flex flex-wrap items-center justify-between gap-6 p-6 sm:p-8">
                  <div className="max-w-xl space-y-2">
                    <h2 className={subtitle}>
                      {reading
                        ? "Phantom is reading the guide."
                        : statements.length > 0
                          ? "This version was not read yet."
                          : "First, let Phantom read the guide."}
                    </h2>
                    <p className="text-sm leading-relaxed text-muted-foreground">
                      It lists every statement the guide makes. Those are what it checks
                      against a new release.
                    </p>
                  </div>
                  {readButton(button.main)}
                </section>
              )}
              <Checks
                documentId={documentId}
                checks={detail.checks}
                order={statements.map((s) => s.id)}
                ready={ready}
                incomplete={doc.statements_note !== null}
                hasOlderVersion={versions.some(
                  (v) => v.status === "ready" && v.version < current
                )}
                versionName={name}
                refresh={refresh}
              />
            </div>

            <div hidden={view !== "statements"} className="space-y-10">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <p className="max-w-xl text-muted-foreground">
                  What this guide claims, each with the words it came from.
                </p>
                {readButton(statements.length > 0 ? button.soft : button.main)}
              </div>
              <Notice kind="unsure">{doc.statements_note}</Notice>
              {statements.length > 0 && followed < current && (
                <Notice kind="unsure">Not compared with {name(current)} yet.</Notice>
              )}
              {doc.statements_status === "ready" &&
                !doc.statements_note &&
                statements.length === 0 && (
                  <p className="text-muted-foreground">Phantom found no statements in it.</p>
                )}
              <StatementList
                title="Their words changed"
                help="These may be out of date: the words they came from are gone or edited."
                list={lost}
                note={(s) => `Gone or edited in ${name(lostIn(s))}`}
              />
              <StatementList
                title={lost.length > 0 ? "Their words are still there" : "All statements"}
                list={kept}
              />
            </div>

            <div
              hidden={view !== "versions"}
              className="grid items-start gap-x-10 gap-y-12 grid-cols-[minmax(0,1fr)] lg:grid-cols-[minmax(0,1fr)_20rem]"
            >
              <section className="min-w-0">
                <h2 className={subtitle}>
                  {shown < 2 || !changes
                    ? "What changed"
                    : `From ${name(changes.from_version)} to ${name(changes.to_version)}`}
                </h2>
                {shown < 2 && (
                  <p className="mt-2 text-muted-foreground">
                    Add a newer version to see what changed.
                  </p>
                )}
                {shown >= 2 && changesError && (
                  <p className="mt-2 text-muted-foreground">{changesError}</p>
                )}
                {shown >= 2 && changes?.to_version === shown && (
                  <>
                    <p className="mt-2 text-muted-foreground">
                      {many(changes.total, "passage")} changed, {changes.unchanged} stayed the
                      same.
                      {changes.changes.length < changes.total &&
                        ` These are the first ${changes.changes.length}.`}
                    </p>
                    <ul className="mt-2 divide-y">
                      {changes.changes.map((c, i) => (
                        <ChangeCard key={i} change={c} />
                      ))}
                    </ul>
                  </>
                )}
              </section>

              <aside className="space-y-8 max-lg:order-first">
                <ol className="space-y-1">
                  {versions.map((v) => {
                    const row = "block w-full rounded-2xl px-4 py-3 text-left text-sm";
                    const inside = (
                      <>
                        <span className="flex items-baseline justify-between gap-3">
                          <span className="font-medium break-all">{name(v.version)}</span>
                          {v.version === current && (
                            <span className="text-muted-foreground">Current</span>
                          )}
                        </span>
                        <span className="text-muted-foreground">{day(v.created_at)}</span>
                        {v.status === "processing" && (
                          <span className="block text-unsure">Reading it now...</span>
                        )}
                        {v.status === "failed" && (
                          <span className="block break-words text-wrong">
                            Could not be read. {v.error}
                          </span>
                        )}
                      </>
                    );
                    return (
                      <li key={v.id}>
                        {v.status === "ready" && v.version > 1 ? (
                          <button
                            onClick={() => setChosen(v.version)}
                            aria-pressed={v.version === shown}
                            className={cn(
                              row,
                              v.version === shown ? "bg-secondary" : "hover:bg-secondary/40"
                            )}
                          >
                            {inside}
                          </button>
                        ) : (
                          <div className={row}>{inside}</div>
                        )}
                      </li>
                    );
                  })}
                </ol>
                <div className="space-y-4">
                  <Field label="Release of the new version (optional)">
                    <input
                      value={label}
                      onChange={(e) => setLabel(e.target.value)}
                      maxLength={60}
                      placeholder="v1.6"
                      className={input}
                    />
                  </Field>
                  <DropFile title="Add a newer version" busy={busy || uploading} choose={upload} />
                </div>
              </aside>
            </div>

            <div hidden={view !== "watch"}>
              <Watch documentId={documentId} />
            </div>
          </>
        )}
      </Page>
    </AppShell>
  );
}
