"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";
import { KIND_COLOR, layoutSpans, type Span } from "@/lib/traceLayout";

type Summary = {
  id: string;
  kind: string;
  status: "ok" | "error";
  error: string | null;
  input_preview: string | null;
  duration_ms: number;
  span_count: number;
  llm_calls: number;
  created_at: string;
};
type Detail = Summary & { spans: Span[] };

const fmt = (ms: number | null) =>
  ms === null ? "-" : ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`;

function Waterfall({ trace }: { trace: Detail }) {
  const [open, setOpen] = useState<string | null>(null);
  const rows = layoutSpans(trace.spans, trace.duration_ms);
  const top = useRef<HTMLElement>(null);
  // It opens above the list, which may be out of sight.
  useEffect(() => {
    top.current?.scrollIntoView({ block: "nearest" });
  }, []);

  return (
    <section ref={top} className="rounded border p-4">
      <div className="mb-3 flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h2 className="font-semibold">
          {trace.kind} request - {fmt(trace.duration_ms)}
        </h2>
        <span className="text-sm text-muted-foreground">
          {trace.span_count} spans, {trace.llm_calls} model call
          {trace.llm_calls === 1 ? "" : "s"}
        </span>
        {trace.status === "error" && (
          <span className="text-sm text-wrong">failed: {trace.error}</span>
        )}
      </div>
      {trace.input_preview && (
        <p className="mb-3 text-sm text-muted-foreground">&ldquo;{trace.input_preview}&rdquo;</p>
      )}

      <div className="mb-2 flex gap-3 text-xs text-muted-foreground">
        {Object.entries(KIND_COLOR).map(([kind, color]) => (
          <span key={kind} className="flex items-center gap-1">
            <span className={`inline-block h-2 w-2 rounded-sm ${color}`} />
            {kind}
          </span>
        ))}
      </div>

      {rows.length === 0 && (
        <p className="text-sm text-muted-foreground">No spans were recorded.</p>
      )}
      <ul className="space-y-1">
        {rows.map(({ span, depth, left, width }) => (
          <li key={span.id}>
            <button
              onClick={() => setOpen(open === span.id ? null : span.id)}
              className="grid w-full grid-cols-[14rem_1fr_5rem] items-center gap-2 text-left text-sm hover:bg-muted"
              aria-expanded={open === span.id}
            >
              <span
                className={`truncate font-mono ${span.status === "error" ? "text-wrong" : ""}`}
                style={{ paddingLeft: `${depth * 12}px` }}
                title={span.name}
              >
                {span.name}
              </span>
              <span className="relative h-4 rounded bg-muted">
                <span
                  className={`absolute top-0 h-4 rounded ${
                    span.status === "error"
                      ? "bg-red-500"
                      : (KIND_COLOR[span.kind] ?? "bg-muted0")
                  }`}
                  style={{ left: `${left}%`, width: `${width}%` }}
                />
              </span>
              <span className="text-right text-muted-foreground">
                {fmt(span.duration_ms)}
              </span>
            </button>
            {open === span.id && (
              <pre className="mt-1 mb-2 ml-4 overflow-x-auto rounded bg-muted p-2 text-xs">
                {JSON.stringify(
                  {
                    started_at: `+${span.start_ms} ms`,
                    status: span.status,
                    ...(span.error ? { error: span.error } : {}),
                    ...span.attrs,
                  },
                  null,
                  2
                )}
              </pre>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function TracesPage() {
  const { user } = useAuth();
  const [traces, setTraces] = useState<Summary[] | null>(null);
  const [selected, setSelected] = useState<Detail | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setTraces((await api("/api/traces?limit=50")).traces);
      setMessage(null);
    } catch (e) {
      setMessage((e as Error).message);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    const timer = setTimeout(refresh, 0);
    return () => clearTimeout(timer);
  }, [user, refresh]);

  const select = async (id: string) => {
    try {
      setSelected(await api(`/api/traces/${id}`));
      setMessage(null);
    } catch (e) {
      setMessage((e as Error).message);
    }
  };

  return (
    <AppShell>
      <header className="flex items-center justify-between border-b p-4">
        <div>
          <h1 className="text-xl font-bold">Traces</h1>
          <p className="text-sm text-muted-foreground">
            Where each answer&apos;s time went: memory, document search, every
            model attempt (including fallbacks) and tool call. Your latest 200
            are kept.
          </p>
        </div>
        <button onClick={refresh} className="rounded border px-3 py-1 text-sm">
          Refresh
        </button>
      </header>

      <div className="space-y-6 p-4">
        {message && <p className="text-wrong">{message}</p>}
        {!message && !traces && <p className="text-muted-foreground">Loading...</p>}
        {traces && traces.length === 0 && (
          <p className="text-muted-foreground">
            No traces yet. Send a chat message, then refresh.
          </p>
        )}

        {selected && <Waterfall key={selected.id} trace={selected} />}

        {traces && traces.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-muted-foreground">
                <tr>
                  <th className="py-1">When</th>
                  <th>Mode</th>
                  <th>Request</th>
                  <th>Status</th>
                  <th>Duration</th>
                  <th>Model calls</th>
                </tr>
              </thead>
              <tbody>
                {traces.map((t) => (
                  <tr
                    key={t.id}
                    onClick={() => select(t.id)}
                    className={`cursor-pointer border-t hover:bg-muted ${
                      selected?.id === t.id ? "bg-muted" : ""
                    }`}
                  >
                    <td className="py-1">
                      {new Date(t.created_at).toLocaleString()}
                    </td>
                    <td>{t.kind}</td>
                    <td className="max-w-xs text-muted-foreground">
                      {/* The row takes the click; the button is for the keyboard. */}
                      <button
                        aria-pressed={selected?.id === t.id}
                        className="block w-full truncate text-left"
                      >
                        {t.input_preview || "Show the steps"}
                      </button>
                    </td>
                    <td className={t.status === "ok" ? "" : "text-wrong"}>
                      {t.status}
                    </td>
                    <td>{fmt(t.duration_ms)}</td>
                    <td>{t.llm_calls}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
