"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";
import { button, Loading, many, moment, Notice, Page, subtitle } from "@/components/kit";
import { cn } from "@/lib/utils";
import { KINDS, layoutSpans, type Span } from "@/lib/traceLayout";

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

const time = (ms: number | null) =>
  ms === null ? "-" : ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`;

/** One answer: what happened when, from left to right. */
function Waterfall({ trace }: { trace: Detail }) {
  const [open, setOpen] = useState<string | null>(null);
  const rows = layoutSpans(trace.spans, trace.duration_ms);
  const kinds = Object.keys(KINDS).filter((k) => trace.spans.some((s) => s.kind === k));
  return (
    <section className="pane space-y-6 p-6 sm:p-8">
      <div className="space-y-2">
        <h2 className={cn(subtitle, "break-words")}>{trace.input_preview || "This answer"}</h2>
        <p className="text-sm text-muted-foreground">
          {time(trace.duration_ms)} in all, {many(trace.span_count, "step")},{" "}
          {many(trace.llm_calls, "model call")}
        </p>
      </div>
      {trace.status === "error" && <Notice>It failed: {trace.error}</Notice>}
      {kinds.length > 0 && (
        <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted-foreground">
          {kinds.map((kind) => (
            <li key={kind} className="flex items-center gap-2">
              <span
                aria-hidden
                className="size-2.5 rounded-[3px]"
                style={{ background: KINDS[kind].color }}
              />
              {KINDS[kind].label}
            </li>
          ))}
        </ul>
      )}
      {rows.length === 0 && (
        <p className="text-sm text-muted-foreground">No steps were recorded.</p>
      )}
      <ul className="-mx-3">
        {rows.map(({ span, depth, left, width }) => (
          <li key={span.id}>
            <button
              onClick={() => setOpen(open === span.id ? null : span.id)}
              className="grid w-full grid-cols-[1fr_auto] items-center gap-x-4 gap-y-2 rounded-xl px-3 py-2.5 text-left text-sm hover:bg-secondary/40 sm:grid-cols-[minmax(0,11rem)_1fr_3.5rem]"
              aria-expanded={open === span.id}
            >
              <span
                className={cn(
                  "truncate font-mono text-[13px]",
                  span.status === "error" && "text-wrong"
                )}
                style={{ paddingLeft: `${depth * 12}px` }}
                title={span.name}
              >
                {span.name}
              </span>
              <span className="text-right text-muted-foreground tabular-nums sm:order-last">
                {time(span.duration_ms)}
              </span>
              <span className="relative h-2 max-sm:col-span-2">
                <span
                  className="absolute h-2 rounded-r"
                  style={{
                    left: `${left}%`,
                    width: `${width}%`,
                    background:
                      span.status === "error"
                        ? "var(--wrong)"
                        : (KINDS[span.kind] ?? KINDS.stage).color,
                  }}
                />
              </span>
            </button>
            {open === span.id && (
              <pre className="mx-3 mt-1 mb-3 overflow-x-auto rounded-2xl border bg-background p-4 text-xs leading-relaxed">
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

  const place = useRef<HTMLDivElement>(null);

  const refresh = useCallback(async () => {
    try {
      const list: Summary[] = (await api("/api/traces?limit=50")).traces;
      setTraces(list);
      setMessage(null);
      if (list[0]) setSelected(await api(`/api/traces/${list[0].id}`));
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
      // On a phone it opens above the list, which may be out of sight.
      place.current?.scrollIntoView({ block: "nearest" });
    } catch (e) {
      setMessage((e as Error).message);
    }
  };

  return (
    <AppShell>
      <Page
        title="Where the time of each answer went."
        intro="Memory, search in your guides, every model that was tried and every tool. The latest 200 answers are kept."
        action={
          <button onClick={refresh} className={button.soft}>
            Refresh
          </button>
        }
      >
        <div className="space-y-8">
          <Notice>{message}</Notice>
          {!message && !traces && <Loading>Fetching the latest answers...</Loading>}
          {traces?.length === 0 && (
            <p className="text-muted-foreground">
              Nothing here yet. Ask something in a chat, then refresh.
            </p>
          )}
          {traces && traces.length > 0 && (
            <div className="grid items-start gap-8 grid-cols-[minmax(0,1fr)] lg:grid-cols-[19rem_minmax(0,1fr)]">
              <div ref={place} className="min-w-0 scroll-mt-6 lg:sticky lg:top-8 lg:order-last">
                {selected ? <Waterfall key={selected.id} trace={selected} /> : <Loading />}
              </div>
              <ul className="space-y-1">
                {traces.map((t) => (
                  <li key={t.id}>
                    <button
                      onClick={() => select(t.id)}
                      aria-pressed={selected?.id === t.id}
                      className={cn(
                        "block w-full rounded-2xl px-4 py-3 text-left text-sm",
                        selected?.id === t.id ? "bg-secondary" : "hover:bg-secondary/40"
                      )}
                    >
                      <span className="flex items-baseline justify-between gap-4">
                        <span className="truncate font-medium">
                          {t.input_preview || "An answer"}
                        </span>
                        <span className="shrink-0 text-muted-foreground tabular-nums">
                          {time(t.duration_ms)}
                        </span>
                      </span>
                      <span className="block truncate text-muted-foreground">
                        {t.status === "error" && <span className="text-wrong">Failed, </span>}
                        {t.kind}, {moment(t.created_at)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </Page>
    </AppShell>
  );
}
