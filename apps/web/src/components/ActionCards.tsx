"use client";

import { useCallback, useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";

export type Action = {
  id: string;
  tool: string;
  summary: string;
  args: Record<string, unknown>;
  status: "pending" | "executing" | "executed" | "rejected" | "failed";
  result: {
    error?: string;
    filename?: string;
    outcome_unknown?: boolean;
  } | null;
  after_untrusted: boolean;
  created_at: string;
};

const API = process.env.NEXT_PUBLIC_API_URL;

export async function authHeader() {
  const { data } = await supabase.auth.getSession();
  return { Authorization: `Bearer ${data.session?.access_token}` };
}

async function download(action: Action) {
  const res = await fetch(`${API}/api/actions/${action.id}/download`, {
    headers: await authHeader(),
  });
  if (!res.ok) return;
  const url = URL.createObjectURL(await res.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = action.result?.filename ?? "download";
  link.click();
  URL.revokeObjectURL(url);
}

const STATUS_LABEL: Record<Action["status"], string> = {
  pending: "Waiting for your approval",
  executing: "Running...",
  executed: "Done",
  rejected: "Rejected",
  failed: "Failed",
};

function Card({ action, onDecided }: { action: Action; onDecided: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const decide = async (decision: "approve" | "reject") => {
    setBusy(true);
    setError(null);
    const res = await fetch(`${API}/api/actions/${action.id}/${decision}`, {
      method: "POST",
      headers: await authHeader(),
    });
    if (!res.ok) {
      const body = await res.json().catch(() => null);
      setError(body?.detail ?? "Could not do that. Please try again.");
    }
    setBusy(false);
    onDecided();
  };

  return (
    <div className="rounded-lg border bg-white p-3 text-sm">
      <p className="font-semibold">{action.summary}</p>
      {action.after_untrusted && (
        <p className="mt-1 text-amber-700">
          The assistant had read web pages or documents before proposing this.
          Check that it is really what you asked for.
        </p>
      )}
      {/* Show exactly what will run, not only the summary. */}
      <dl className="mt-2 space-y-1 text-xs text-gray-600">
        {Object.entries(action.args).map(([key, value]) => (
          <div key={key} className="flex gap-2">
            <dt className="shrink-0 font-mono">{key}</dt>
            <dd className="whitespace-pre-wrap break-all">{String(value)}</dd>
          </div>
        ))}
      </dl>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <span
          className={action.status === "failed" ? "text-red-600" : "text-gray-500"}
        >
          {action.result?.outcome_unknown
            ? "Not sure it finished"
            : STATUS_LABEL[action.status]}
          {action.result?.error ? `: ${action.result.error}` : ""}
        </span>
        {action.status === "pending" && (
          <>
            <button
              onClick={() => decide("approve")}
              disabled={busy}
              className="rounded bg-black px-3 py-1 text-white disabled:opacity-50"
            >
              Approve
            </button>
            <button
              onClick={() => decide("reject")}
              disabled={busy}
              className="rounded border px-3 py-1 disabled:opacity-50"
            >
              Reject
            </button>
          </>
        )}
        {action.status === "executed" && action.result?.filename && (
          <button onClick={() => download(action)} className="underline">
            Download {action.result.filename}
          </button>
        )}
      </div>
      {error && <p className="mt-1 text-red-600">{error}</p>}
    </div>
  );
}

/** Cards for one conversation, or (without an id) every recent action. */
export default function ActionCards({
  conversationId,
  refreshKey = 0,
  emptyText,
}: {
  conversationId?: string;
  refreshKey?: number;
  emptyText?: string;
}) {
  const [actions, setActions] = useState<Action[]>([]);

  const refresh = useCallback(async () => {
    const query = conversationId
      ? `?conversation_id=${encodeURIComponent(conversationId)}`
      : "";
    const res = await fetch(`${API}/api/actions${query}`, {
      headers: await authHeader(),
    });
    // The API returns newest first; show them in the order they happened.
    if (res.ok) setActions((await res.json()).actions.reverse());
  }, [conversationId]);

  useEffect(() => {
    const timer = setTimeout(refresh, 0);
    return () => clearTimeout(timer);
  }, [refresh, refreshKey]);

  if (actions.length === 0) {
    return emptyText ? <p className="text-gray-500">{emptyText}</p> : null;
  }
  return (
    <div className="space-y-2">
      {actions.map((action) => (
        <Card key={action.id} action={action} onDecided={refresh} />
      ))}
    </div>
  );
}
