"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";
import { button, day, Loading, many, Notice, Page, useConfirm } from "@/components/kit";

type Memory = { id: string; content: string; created_at: string };

export default function MemoryPage() {
  const { user } = useAuth();
  const [memories, setMemories] = useState<Memory[] | null>(null);
  const [enabled, setEnabled] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const { ask, dialog } = useConfirm();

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
    const sure = await ask({
      title: "Forget everything?",
      text: "All that Phantom remembers about you is deleted. This cannot be undone.",
      yes: "Forget it all",
      danger: true,
    });
    if (sure && (await change("", "DELETE"))) await refresh();
  };

  const known = memories?.length ?? 0;
  return (
    <AppShell>
      <Page
        title={known > 0 ? `Phantom remembers ${many(known, "thing")} about you.` : "Memory"}
        intro="Lasting facts from what you said about yourself in a chat, so that later answers fit you. Nothing from guides or web pages is ever saved here."
      >
        {dialog}
        <div className="max-w-3xl space-y-8">
          <Notice>{message}</Notice>
          <label className="pane flex cursor-pointer items-center justify-between gap-6 p-6 sm:px-8">
            <span>
              <span className="block font-medium">Remember things about me</span>
              <span className="text-sm text-muted-foreground">
                {enabled
                  ? "Phantom adds new facts as you chat."
                  : "Nothing new is saved, and what is here is not used."}
              </span>
            </span>
            <input
              type="checkbox"
              role="switch"
              checked={enabled}
              onChange={(e) => toggle(e.target.checked)}
              className="relative h-7 w-12 shrink-0 cursor-pointer appearance-none rounded-full bg-input transition-colors before:absolute before:top-1 before:left-1 before:size-5 before:rounded-full before:bg-foreground before:transition-transform checked:bg-foreground checked:before:translate-x-5 checked:before:bg-background"
            />
          </label>

          {memories === null && !message && <Loading>Remembering...</Loading>}
          {memories?.length === 0 && (
            <p className="text-muted-foreground">
              Nothing remembered yet. Tell Phantom about yourself in a chat, for example your
              projects, or how you like answers written.
            </p>
          )}
          {memories && known > 0 && (
            <>
              <ul className="pane divide-y px-6 sm:px-8">
                {memories.map((m) => (
                  <li key={m.id} className="flex items-baseline justify-between gap-6 py-5">
                    <p className="min-w-0 break-words">
                      {m.content}
                      <span className="block text-sm text-muted-foreground">
                        {day(m.created_at)}
                      </span>
                    </p>
                    <button onClick={() => forget(m)} className={button.text}>
                      Forget<span className="sr-only">: {m.content}</span>
                    </button>
                  </li>
                ))}
              </ul>
              <button onClick={forgetAll} className={button.text}>
                Forget everything
              </button>
            </>
          )}
        </div>
      </Page>
    </AppShell>
  );
}
