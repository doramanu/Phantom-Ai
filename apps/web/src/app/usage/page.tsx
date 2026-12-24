"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";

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

const ms = (v: number | null) => (v === null ? "-" : `${v} ms`);

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded border p-4">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="text-2xl font-semibold">{value}</p>
    </div>
  );
}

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

  return (
    <AppShell>
      <header className="flex items-center justify-between border-b p-4">
        <h1 className="text-xl font-bold">Usage</h1>
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="rounded border px-2 py-1 text-sm"
          aria-label="Time range"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
        </select>
      </header>

      <div className="space-y-6 p-4">
        {error && <p className="text-wrong">{error}</p>}
        {!error && !usage && <p className="text-muted-foreground">Loading usage...</p>}

        {usage && (
          <>
            <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat label="Successful requests" value={usage.successful} />
              <Stat label="Failed attempts" value={usage.failed_attempts} />
              <Stat label="Fallbacks used" value={usage.fallbacks_used} />
              <Stat
                label="Tokens (in / out)"
                value={`${usage.prompt_tokens} / ${usage.completion_tokens}`}
              />
              <Stat label="Median latency" value={ms(usage.latency_p50_ms)} />
              <Stat label="p95 latency" value={ms(usage.latency_p95_ms)} />
              <Stat
                label="Median time to first token"
                value={ms(usage.first_token_p50_ms)}
              />
            </section>

            <section>
              <h2 className="mb-2 font-semibold">By model</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-muted-foreground">
                    <tr>
                      <th className="py-1">Model</th>
                      <th>Attempts</th>
                      <th>Errors</th>
                      <th>Tokens in</th>
                      <th>Tokens out</th>
                      <th>Avg latency</th>
                    </tr>
                  </thead>
                  <tbody>
                    {usage.models.map((m) => (
                      <tr key={m.model} className="border-t">
                        <td className="py-1 font-mono">{m.model}</td>
                        <td>{m.requests}</td>
                        <td>{m.errors}</td>
                        <td>{m.prompt_tokens}</td>
                        <td>{m.completion_tokens}</td>
                        <td>{ms(m.avg_latency_ms)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section>
              <h2 className="mb-2 font-semibold">Recent requests</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-muted-foreground">
                    <tr>
                      <th className="py-1">When</th>
                      <th>Purpose</th>
                      <th>Tier</th>
                      <th>Model</th>
                      <th>Status</th>
                      <th>Latency</th>
                      <th>Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {usage.recent.map((r, i) => (
                      <tr key={i} className="border-t align-top">
                        <td className="py-1">
                          {new Date(r.created_at).toLocaleString()}
                        </td>
                        <td>{r.purpose}</td>
                        <td>{r.tier ?? "-"}</td>
                        <td className="font-mono">
                          {r.provider}/{r.model}
                        </td>
                        <td className={r.status === "ok" ? "" : "text-wrong"}>
                          {r.status}
                        </td>
                        <td>{ms(r.latency_ms)}</td>
                        <td className="text-muted-foreground">
                          {r.error ??
                            (r.fell_back_from
                              ? `fell back from ${r.fell_back_from}`
                              : "")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        )}
      </div>
    </AppShell>
  );
}
