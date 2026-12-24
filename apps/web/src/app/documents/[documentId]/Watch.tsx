"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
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

  const input = "rounded border px-2 py-1 text-sm";
  const button = "rounded border px-3 py-1 text-sm disabled:opacity-50";
  return (
    <section className="space-y-2">
      <h2 className="font-bold">Watch for new releases</h2>
      <p className="text-sm text-muted-foreground">
        For Python and JavaScript packages. When a new release comes out, Phantom checks
        this guide, tests the alarms and prepares fixes. It never publishes them: you find
        everything in the <Link href="/report" className="underline">report</Link>.
      </p>
      {loaded && !byItself && (
        <p className="text-sm text-unsure">
          Phantom does not look by itself yet (NIGHT_WORK is off in the API settings).
          &ldquo;Look now&rdquo; works.
        </p>
      )}
      {loaded && !watch && (
        <form
          className="flex flex-wrap items-center gap-2"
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
            label="Package to watch"
          />
          <input
            value={release}
            onChange={(e) => setRelease(e.target.value)}
            placeholder="Guide is right for, e.g. 0.27.0"
            aria-label="Release the guide is right for"
            maxLength={40}
            required
            className={`w-60 ${input}`}
          />
          <button disabled={busy} className={button}>
            {busy ? "Looking..." : "Watch"}
          </button>
        </form>
      )}
      {watch && (
        <div className="space-y-2 text-sm">
          <p>
            Watching <strong>{plainName(watch.package)}</strong>, seen up to {watch.last_release}.{" "}
            <span className="text-muted-foreground">
              {watch.looked_at
                ? `Last look: ${new Date(watch.looked_at).toLocaleString()}.`
                : "Not looked yet."}
            </span>
          </p>
          {watch.note && <p className="text-unsure">{watch.note}</p>}
          <div className="flex gap-2">
            <button
              onClick={() =>
                act(
                  () => call(`${path}/look`, { method: "POST" }),
                  "Phantom is looking. New work appears in the report."
                )
              }
              disabled={busy}
              className={button}
            >
              Look now
            </button>
            <button
              onClick={() => act(() => call(path, { method: "DELETE" }))}
              disabled={busy}
              className={button}
            >
              Stop watching
            </button>
          </div>
        </div>
      )}
      {message && <p className="text-sm text-muted-foreground">{message}</p>}
      {error && (
        <p role="alert" className="text-sm text-wrong">
          {error}
        </p>
      )}
    </section>
  );
}
