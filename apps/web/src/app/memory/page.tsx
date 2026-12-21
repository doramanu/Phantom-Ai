"use client";

import { useCallback, useEffect, useState } from "react";
import { supabase } from "@/lib/supabase";
import { useAuth } from "@/context/AuthContext";
import Sidebar from "@/components/Sidebar";

type Memory = { id: string; content: string; created_at: string };

const API = process.env.NEXT_PUBLIC_API_URL;

async function authHeader() {
  const { data } = await supabase.auth.getSession();
  return { Authorization: `Bearer ${data.session?.access_token}` };
}

export default function MemoryPage() {
  const { user, loading } = useAuth();
  const [memories, setMemories] = useState<Memory[] | null>(null);
  const [enabled, setEnabled] = useState(true);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const res = await fetch(`${API}/api/memory`, {
      headers: await authHeader(),
    });
    if (res.ok) {
      const body = await res.json();
      setMemories(body.memories);
      setEnabled(body.enabled);
    } else {
      setMessage("Could not load memory. Did you run the SQL migrations?");
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    // Deferred so state is not set synchronously inside the effect body.
    const timer = setTimeout(refresh, 0);
    return () => clearTimeout(timer);
  }, [user, refresh]);

  const toggle = async (value: boolean) => {
    setEnabled(value);
    const res = await fetch(`${API}/api/memory/settings`, {
      method: "PUT",
      headers: { ...(await authHeader()), "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: value }),
    });
    if (!res.ok) {
      setEnabled(!value);
      setMessage("Could not change the setting.");
    }
  };

  const forget = async (memory: Memory) => {
    const res = await fetch(`${API}/api/memory/${memory.id}`, {
      method: "DELETE",
      headers: await authHeader(),
    });
    if (!res.ok) setMessage("Could not delete this memory.");
    await refresh();
  };

  const forgetAll = async () => {
    if (!confirm("Forget everything? This cannot be undone.")) return;
    const res = await fetch(`${API}/api/memory`, {
      method: "DELETE",
      headers: await authHeader(),
    });
    if (!res.ok) setMessage("Could not clear memory.");
    await refresh();
  };

  if (loading) return <main className="p-8">Loading...</main>;

  if (!user) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <p>
          Please <a href="/login" className="underline">log in</a>.
        </p>
      </main>
    );
  }

  return (
    <div className="flex h-screen">
      <Sidebar />

      <main className="flex-1 overflow-y-auto">
        <header className="border-b p-4">
          <h1 className="text-xl font-bold">Memory</h1>
          <p className="text-sm text-gray-500">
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

          {message && <p className="text-red-600">{message}</p>}
          {memories === null && !message && (
            <p className="text-gray-400">Loading memory...</p>
          )}
          {memories?.length === 0 && (
            <p className="text-gray-500">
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
                      <p className="text-xs text-gray-400">
                        {new Date(m.created_at).toLocaleDateString()}
                      </p>
                    </div>
                    <button
                      onClick={() => forget(m)}
                      className="underline text-gray-600"
                    >
                      Forget
                    </button>
                  </li>
                ))}
              </ul>
              <button onClick={forgetAll} className="text-sm underline text-red-600">
                Forget everything
              </button>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
