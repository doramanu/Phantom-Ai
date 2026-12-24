"use client";

import { Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";
import { Health } from "@/components/GuideLine";
import type { Guide, HomeData } from "@/components/HomeView";
import {
  button,
  DropFile,
  Field,
  input,
  Loading,
  many,
  Notice,
  Page,
  subtitle,
  useConfirm,
} from "@/components/kit";
import { plainName } from "@/lib/packages";
import Projects from "./Projects";

type Doc = {
  id: string;
  filename: string;
  status: "processing" | "ready" | "failed";
  error: string | null;
  current_version: number;
};

function GuideRow({ doc: d, guide, remove }: { doc: Doc; guide?: Guide; remove: () => void }) {
  const problems = guide?.open_problems ?? 0;
  const facts = [
    guide?.last_check
      ? `checked against ${guide.last_check.against}`
      : guide?.watched_package
        ? `watching ${plainName(guide.watched_package)}`
        : "never checked",
    d.current_version > 1 && `version ${d.current_version}`,
  ].filter(Boolean);
  const inside = (
    <>
      <span className="min-w-0 flex-1 space-y-1">
        <span className="block font-medium break-all">{d.filename}</span>
        <span className="block text-sm break-words text-muted-foreground">
          {d.status === "ready" && (
            <>
              {problems > 0 && <span className="text-wrong">{many(problems, "problem")}, </span>}
              {facts.join(", ")}
            </>
          )}
          {d.status === "processing" && <span className="text-unsure">Reading it now...</span>}
          {d.status === "failed" && (
            <span className="text-wrong">Could not be read. {d.error}</span>
          )}
        </span>
      </span>
      {d.status === "ready" && (
        <span className="hidden w-40 shrink-0 sm:block lg:w-64">
          <Health problems={problems} checked={!!guide?.last_check} />
        </span>
      )}
    </>
  );
  const row = "flex min-w-0 flex-1 items-center gap-8 py-5 pl-6 sm:pl-8";
  return (
    <li className="flex items-center gap-4 pr-4 hover:bg-secondary/30 sm:pr-6">
      {d.status === "ready" ? (
        <Link href={`/documents/${d.id}`} className={row}>
          {inside}
        </Link>
      ) : (
        <div className={row}>{inside}</div>
      )}
      <button
        onClick={remove}
        aria-label={`Delete ${d.filename}`}
        title="Delete"
        className="rounded-full p-2.5 text-muted-foreground hover:bg-secondary hover:text-foreground"
      >
        <Trash2 className="size-4" strokeWidth={1.75} aria-hidden />
      </button>
    </li>
  );
}

export default function DocumentsPage() {
  const { user } = useAuth();
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [label, setLabel] = useState("");
  const [health, setHealth] = useState(new Map<string, Guide>());
  const { ask, dialog } = useConfirm();

  const refresh = useCallback(async () => {
    try {
      setDocs(await api("/api/documents"));
      setLoadError(null);
    } catch (e) {
      setLoadError((e as Error).message);
    }
    // The list also works without it.
    const home: HomeData | null = await api("/api/home").catch(() => null);
    if (home) setHealth(new Map(home.guides.map((g) => [g.id, g])));
  }, []);

  useEffect(() => {
    if (!user) return;
    // Deferred so state is not set synchronously inside the effect body.
    const timer = setTimeout(refresh, 0);
    return () => clearTimeout(timer);
  }, [user, refresh]);

  // While anything is still processing, check again every 3 seconds.
  const anyProcessing = docs?.some((d) => d.status === "processing") ?? false;
  useEffect(() => {
    if (!anyProcessing) return;
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [anyProcessing, refresh]);

  const upload = async (file: File) => {
    setUploading(true);
    setMessage(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("label", label);
      await api("/api/documents", "POST", form);
      setLabel("");
      await refresh();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const remove = async (doc: Doc) => {
    const sure = await ask({
      title: `Delete ${doc.filename}?`,
      text: "Its versions, statements, checks and corrections go with it. This cannot be undone.",
      yes: "Delete it",
      danger: true,
    });
    if (!sure) return;
    setMessage(null);
    try {
      await api(`/api/documents/${doc.id}`, "DELETE");
    } catch (e) {
      setMessage((e as Error).message);
    }
    await refresh();
  };

  const needy = docs?.filter((d) => health.get(d.id)?.open_problems).length ?? 0;
  const title = !docs
    ? "Guides"
    : docs.length === 0
      ? "Give Phantom a guide to look after."
      : needy > 0
        ? `${needy} of your ${many(docs.length, "guide")} ${needy === 1 ? "needs" : "need"} you.`
        : docs.length === 1
          ? "Phantom looks after your guide."
          : `Phantom looks after ${docs.length} guides.`;

  return (
    <AppShell>
      <Page
        title={title}
        intro="Every guide is a line. It breaks where a release made a sentence wrong."
        action={
          !!docs?.length && (
            <a href="#add" className={button.main}>
              Add a guide
            </a>
          )
        }
      >
        {dialog}
        <div className="space-y-16">
          {(message || loadError) && (
            <div className="space-y-2">
              <Notice>{message}</Notice>
              <Notice>{loadError}</Notice>
            </div>
          )}
          {docs === null && !loadError && <Loading>Fetching your guides...</Loading>}

          {docs && docs.length > 0 && (
            <ul className="pane divide-y overflow-hidden">
              {docs.map((d) => (
                <GuideRow key={d.id} doc={d} guide={health.get(d.id)} remove={() => remove(d)} />
              ))}
            </ul>
          )}

          <div id="add" className="grid scroll-mt-6 items-start gap-6 grid-cols-[minmax(0,1fr)] lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
            <Projects changed={refresh} />
            <section className="pane space-y-5 p-6 sm:p-8">
              <div className="space-y-2">
                <h2 className={subtitle}>Upload a file</h2>
                <p className="text-sm leading-relaxed text-muted-foreground">
                  For a guide that is not on GitHub. You can add newer versions later.
                </p>
              </div>
              <Field label="Release it was written for (optional)">
                <input
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  maxLength={60}
                  placeholder="v1.5"
                  className={input}
                />
              </Field>
              <DropFile title="Drop a guide here, or choose one" busy={uploading} choose={upload} />
            </section>
          </div>
        </div>
      </Page>
    </AppShell>
  );
}
