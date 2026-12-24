"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";
import { Fold, Loading, many, moment, Notice, Page, subtitle, Tabs } from "@/components/kit";
import { cn } from "@/lib/utils";

type ModelRow = {
  model: string;
  requests: number;
  errors: number;
  prompt_tokens: number;
  completion_tokens: number;
  avg_latency_ms: number | null;
};

type RecentRow = {
  created_at: string;
  purpose: string;
  tier: string | null;
  provider: string;
  model: string;
  status: "ok" | "error";
  error: string | null;
  fell_back_from: string | null;
  latency_ms: number | null;
  first_token_ms: number | null;
};

type Usage = {
  days: number;
  total_attempts: number;
  successful: number;
  failed_attempts: number;
  fallbacks_used: number;
  prompt_tokens: number;
  completion_tokens: number;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
  first_token_p50_ms: number | null;
  models: ModelRow[];
  recent: RecentRow[];
};

const PERIODS = [7, 30, 90];
const time = (ms: number | null) =>
  ms === null ? "-" : ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`;
const short = (n: number) =>
  n.toLocaleString("en", { notation: "compact", maximumFractionDigits: 1 });

const KINDS = {
  ok: { label: "Answered", color: "bg-[#8b8b98]" },
  fallback: { label: "Another model had to step in", color: "bg-unsure" },
  error: { label: "Failed", color: "bg-wrong" },
};
const kindOf = (r: RecentRow) =>
  r.status === "error" ? "error" : r.fell_back_from ? "fallback" : "ok";

/** The latest requests, oldest first: the higher, the longer it took. */
function Recent({ rows }: { rows: RecentRow[] }) {
  const [at, setAt] = useState<number | null>(null);
  const list = [...rows].reverse();
  const longest = Math.max(1, ...list.map((r) => r.latency_ms ?? 0));
  const row = at === null ? null : list[at];
  return (
    <div className="pane p-6 sm:p-8">
      <div className="flex flex-wrap justify-between gap-x-6 gap-y-2 text-sm">
        <p className="min-h-10 break-words sm:min-h-5">
          {row ? (
            <>
              <span className="font-medium">{time(row.latency_ms)}</span>{" "}
              <span className="text-muted-foreground">
                {row.purpose}, {row.model}, {moment(row.created_at)}
              </span>
            </>
          ) : (
            <span className="text-muted-foreground">Slowest: {time(longest)}</span>
          )}
        </p>
        <ul className="flex flex-wrap gap-x-5 gap-y-1 text-muted-foreground">
          {Object.values(KINDS).map((k) => (
            <li key={k.label} className="flex items-center gap-2">
              <span aria-hidden className={cn("size-2.5 rounded-[3px]", k.color)} />
              {k.label}
            </li>
          ))}
        </ul>
      </div>
      <div
        aria-hidden
        onPointerLeave={() => setAt(null)}
        className="mt-6 flex h-40 border-b"
      >
        {list.map((r, i) => (
          <span
            key={i}
            onPointerEnter={() => setAt(i)}
            onPointerDown={() => setAt(i)}
            className="flex min-w-0 flex-1 items-end justify-center px-px"
          >
            <span
              className={cn(
                "w-full max-w-6 rounded-t transition-opacity",
                KINDS[kindOf(r)].color,
                at !== null && at !== i && "opacity-40"
              )}
              style={{ height: `${Math.max(2, ((r.latency_ms ?? 0) / longest) * 100)}%` }}
            />
          </span>
        ))}
      </div>
      <p className="mt-2 flex justify-between text-xs text-muted-foreground">
        <span>Older</span>
        <span>Newest</span>
      </p>
    </div>
  );
}

const head = "pb-3 pr-6 text-left font-normal text-muted-foreground";
const cell = "border-t py-3 pr-6 align-top";

export default function UsagePage() {
  const { user } = useAuth();
  const [days, setDays] = useState(30);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let active = true; // an older, slower answer must not replace a newer one
    api(`/api/usage?days=${days}`).then(
      (body) => {
        if (!active) return;
        setUsage(body);
        setError(null);
      },
      (e: Error) => active && setError(e.message)
    );
    return () => {
      active = false;
    };
  }, [user, days]);

  const facts = usage && [
    ["Usual answer time", time(usage.latency_p50_ms)],
    ["Slowest 5 in 100", `over ${time(usage.latency_p95_ms)}`],
    ["First words after", time(usage.first_token_p50_ms)],
    ["Text read", `${short(usage.prompt_tokens)} tokens`],
    ["Text written", `${short(usage.completion_tokens)} tokens`],
  ];
  const most = Math.max(1, ...(usage?.models.map((m) => m.requests) ?? []));

  return (
    <AppShell>
      <Page
        title={
          usage ? `${many(usage.successful, "answer")} in the last ${usage.days} days.` : "Usage"
        }
        intro={
          usage &&
          (usage.total_attempts === 0
            ? "Ask something in a chat, and it shows up here."
            : usage.failed_attempts === 0
              ? "Every request worked the first time."
              : `${many(usage.failed_attempts, "try", "tries")} failed, and another model stepped in ${many(usage.fallbacks_used, "time")}.`)
        }
        action={
          <Tabs
            label="Time range"
            value={String(days)}
            choose={(value) => setDays(Number(value))}
            options={PERIODS.map((n) => ({ value: String(n), label: `${n} days` }))}
          />
        }
      >
        {error && <Notice>{error}</Notice>}
        {!error && !usage && <Loading>Counting...</Loading>}

        {usage && usage.total_attempts > 0 && (
          <div className="space-y-14">
            <dl className="grid grid-cols-2 gap-x-6 gap-y-8 sm:grid-cols-3 lg:grid-cols-5">
              {facts!.map(([label, value]) => (
                <div key={label} className="flex flex-col-reverse">
                  <dt className="text-sm text-muted-foreground">{label}</dt>
                  <dd className="text-2xl font-semibold tracking-tight">{value}</dd>
                </div>
              ))}
            </dl>

            <section className="space-y-4">
              <h2 className={subtitle}>How long the latest answers took</h2>
              <Recent rows={usage.recent} />
              <Fold title="Show them as a table">
                <div className="overflow-x-auto">
                  <table className="w-full text-sm whitespace-nowrap">
                    <thead>
                      <tr>
                        {["When", "For", "Model", "Time", "Result"].map((h) => (
                          <th key={h} className={head}>
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {usage.recent.map((r, i) => (
                        <tr key={i}>
                          <td className={cell}>{moment(r.created_at)}</td>
                          <td className={cell}>{r.purpose}</td>
                          <td className={cn(cell, "font-mono text-[13px]")}>{r.model}</td>
                          <td className={cn(cell, "tabular-nums")}>{time(r.latency_ms)}</td>
                          <td className={cn(cell, "min-w-60 whitespace-normal")}>
                            {r.status === "error" ? (
                              <span className="text-wrong">Failed. {r.error}</span>
                            ) : r.fell_back_from ? (
                              <span className="text-unsure">Instead of {r.fell_back_from}</span>
                            ) : (
                              "Answered"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Fold>
            </section>

            <section className="space-y-4">
              <h2 className={subtitle}>Which models answered</h2>
              <ul className="space-y-6">
                {usage.models.map((m) => (
                  <li key={m.model} className="space-y-2">
                    <p className="flex flex-wrap items-baseline justify-between gap-x-6">
                      <span className="font-mono text-sm break-all">{m.model}</span>
                      <span className="text-sm text-muted-foreground">
                        {m.errors > 0 && <span className="text-wrong">{m.errors} failed, </span>}
                        {time(m.avg_latency_ms)} on average,{" "}
                        {short(m.prompt_tokens + m.completion_tokens)} tokens
                      </span>
                    </p>
                    <p className="flex items-center gap-3">
                      <span
                        aria-hidden
                        className="h-2 min-w-1 rounded-r bg-[#8b8b98]"
                        style={{ width: `${(m.requests / most) * 85}%` }}
                      />
                      <span className="text-sm tabular-nums">
                        {m.requests}
                        <span className="sr-only"> requests</span>
                      </span>
                    </p>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        )}
      </Page>
    </AppShell>
  );
}
