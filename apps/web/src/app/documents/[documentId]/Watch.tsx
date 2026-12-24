"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { button, Field, input, Loading, moment, Notice, subtitle } from "@/components/kit";
import PackageName from "@/components/PackageName";
import { fullName, plainName, type Registry } from "@/lib/packages";
import { call } from "./api";

type Watched = {
  package: string;
  last_release: string;
  looked_at: string | null;
  note: string | null;
};

/** Links this guide to a package, so new releases are checked without being asked. */
export default function Watch({ documentId }: { documentId: string }) {
  const [watch, setWatch] = useState<Watched | null>(null);
  const [byItself, setByItself] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [registry, setRegistry] = useState<Registry>("pypi");
  const [name, setName] = useState("");
  const [release, setRelease] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const path = `${documentId}/watch`;

  const load = useCallback(async () => {
    try {
      const body = await call(path);
      setWatch(body.watch);
      setByItself(body.by_itself);
      setLoaded(true);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [path]);

  useEffect(() => {
    const timer = setTimeout(load, 0);
    return () => clearTimeout(timer);
  }, [load]);

  const act = async (action: () => Promise<unknown>, done: string | null = null) => {
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await action();
      await load();
      setMessage(done);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="pane max-w-3xl space-y-6 p-6 sm:p-8">
      <div className="space-y-2">
        <h2 className={subtitle}>
          {watch ? `Watching ${plainName(watch.package)}` : "Let Phantom watch for new releases"}
        </h2>
        <p className="text-sm leading-relaxed text-muted-foreground">
          When a new release comes out, Phantom checks this guide, tests the alarms and prepares
          corrections. It never publishes them: you find everything in the{" "}
          <Link href="/report" className={button.text}>
            report
          </Link>
          .
        </p>
      </div>
      {loaded && !byItself && (
        <Notice kind="unsure">
          Phantom does not look by itself yet (NIGHT_WORK is off in the API settings).
          &ldquo;Look now&rdquo; works.
        </Notice>
      )}
      {!loaded && !error && <Loading />}
      {loaded && !watch && (
        <form
          className="space-y-5"
          onSubmit={(e) => {
            e.preventDefault();
            act(() =>
              call(path, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  package: fullName(registry, name),
                  release: release.trim(),
                }),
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
            <Field label="Release the guide is right for" className="sm:col-span-2">
              <input
                value={release}
                onChange={(e) => setRelease(e.target.value)}
                placeholder="0.27.0"
                maxLength={40}
                required
                className={input}
              />
            </Field>
          </PackageName>
          <button disabled={busy} className={button.main}>
            {busy ? "Looking..." : "Start watching"}
          </button>
        </form>
      )}
      {watch && (
        <>
          <dl className="flex flex-wrap gap-x-12 gap-y-4 text-sm">
            <div>
              <dt className="text-muted-foreground">Checked up to</dt>
              <dd className="font-mono text-base">{watch.last_release}</dd>
            </div>
            <div>
              <dt className="text-muted-foreground">Last look</dt>
              <dd className="text-base">{watch.looked_at ? moment(watch.looked_at) : "Not yet"}</dd>
            </div>
          </dl>
          <Notice kind="unsure">{watch.note}</Notice>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() =>
                act(
                  () => call(`${path}/look`, { method: "POST" }),
                  "Phantom is looking. New work appears in the report."
                )
              }
              disabled={busy}
              className={button.main}
            >
              Look now
            </button>
            <button
              onClick={() => act(() => call(path, { method: "DELETE" }))}
              disabled={busy}
              className={button.soft}
            >
              Stop watching
            </button>
          </div>
        </>
      )}
      {message && <p className="text-sm text-muted-foreground">{message}</p>}
      <Notice>{error}</Notice>
    </section>
  );
}
