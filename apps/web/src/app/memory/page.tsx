"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";

type Memory = { id: string; content: string; created_at: string };

export default function MemoryPage() {
  const { user } = useAuth();
  const [memories, setMemories] = useState<Memory[] | null>(null);
  const [enabled, setEnabled] = useState(true);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const body = await api("/api/memory");
      setMemories(body.memories);
      setEnabled(body.enabled);
    } catch (e) {
      setMessage((e as Error).message);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    // Deferred so state is not set synchronously inside the effect body.
    const timer = setTimeout(refresh, 0);
    return () => clearTimeout(timer);
  }, [user, refresh]);

  const change = async (path: string, method: string, body?: object) => {
    setMessage(null);
    try {
      await api(`/api/memory${path}`, method, body);
      return true;
    } catch (e) {
      setMessage((e as Error).message);
      return false;
    }
  };
  const toggle = async (value: boolean) => {
    setEnabled(value);
    if (!(await change("/settings", "PUT", { enabled: value }))) setEnabled(!value);
  };
  const forget = async (memory: Memory) => {
    if (await change(`/${memory.id}`, "DELETE")) await refresh();
  };
  const forgetAll = async () => {
    if (!confirm("Forget everything? This cannot be undone.")) return;
    if (await change("", "DELETE")) await refresh();
  };

  return (
    <AppShell>
      <header className="border-b p-4">
        <h1 className="text-xl font-bold">Memory</h1>
        <p className="text-sm text-muted-foreground">
          Lasting facts the assistant picked up from things you said about
          yourself, used to personalise later chats. Nothing from documents
          or web pages is ever saved here.
        </p>
      </header>

      <div className="space-y-4 p-4">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(e) => toggle(e.target.checked)}
          />
          Remember things about me
        </label>

        {message && <p className="text-wrong">{message}</p>}
        {memories === null && !message && (
          <p className="text-muted-foreground">Loading memory...</p>
        )}
        {memories?.length === 0 && (
          <p className="text-muted-foreground">
            Nothing remembered yet. Try telling the assistant about yourself,
            for example your name, your projects or how you like answers
            written.
          </p>
        )}

        {memories && memories.length > 0 && (
          <>
            <ul className="space-y-2">
              {memories.map((m) => (
                <li
                  key={m.id}
                  className="flex items-start justify-between gap-4 rounded border p-3 text-sm"
                >
                  <div>
                    <p>{m.content}</p>
                    <p className="text-xs text-muted-foreground">
                      {new Date(m.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <button
                    onClick={() => forget(m)}
                    className="underline text-muted-foreground"
                  >
                    Forget
                  </button>
                </li>
              ))}
            </ul>
            <button onClick={forgetAll} className="text-sm underline text-wrong">
              Forget everything
            </button>
          </>
        )}
      </div>
    </AppShell>
  );
}
