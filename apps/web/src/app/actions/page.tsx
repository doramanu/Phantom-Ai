"use client";

import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import Sidebar from "@/components/Sidebar";
import ActionCards, { authHeader } from "@/components/ActionCards";

type Note = { id: string; title: string; content: string; created_at: string };

const API = process.env.NEXT_PUBLIC_API_URL;

export default function ActionsPage() {
  const { user, loading } = useAuth();
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const loadNotes = useCallback(async () => {
    const res = await fetch(`${API}/api/notes`, {
      headers: await authHeader(),
    });
    if (res.ok) {
      setNotes((await res.json()).notes);
      setMessage(null);
    } else {
      setMessage("Could not load notes. Did you run the SQL migrations?");
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    const timer = setTimeout(loadNotes, 0);
    return () => clearTimeout(timer);
  }, [user, loadNotes, refreshKey]);

  const remove = async (note: Note) => {
    const res = await fetch(`${API}/api/notes/${note.id}`, {
      method: "DELETE",
      headers: await authHeader(),
    });
    if (res.ok) await loadNotes();
    else setMessage("Could not delete that note.");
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
        <header className="flex items-center justify-between border-b p-4">
          <div>
            <h1 className="text-xl font-bold">Actions and notes</h1>
            <p className="text-sm text-gray-500">
              Everything the assistant wanted to do for you. Nothing happens
              until you approve it, and emails are never sent for you.
            </p>
          </div>
          <button
            onClick={() => setRefreshKey((k) => k + 1)}
            className="rounded border px-3 py-1 text-sm"
          >
            Refresh
          </button>
        </header>
        <div className="space-y-8 p-4">
          <section>
            <h2 className="mb-2 font-semibold">Actions</h2>
            <ActionCards
              refreshKey={refreshKey}
              emptyText="No actions yet. Try agent mode: “save a note that...”"
            />
          </section>
          <section>
            <h2 className="mb-2 font-semibold">Notes</h2>
            {message && <p className="text-red-600">{message}</p>}
            {notes && notes.length === 0 && (
              <p className="text-gray-500">No notes yet.</p>
            )}
            <ul className="space-y-2">
              {notes?.map((note) => (
                <li key={note.id} className="rounded border p-3 text-sm">
                  <div className="flex justify-between gap-4">
                    <span className="font-semibold">{note.title}</span>
                    <button onClick={() => remove(note)} className="underline">
                      Delete
                    </button>
                  </div>
                  <p className="whitespace-pre-wrap text-gray-600">
                    {note.content}
                  </p>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-gray-400">
              Approving an action above may add a note: press Refresh.
            </p>
          </section>
        </div>
      </main>
    </div>
  );
}
