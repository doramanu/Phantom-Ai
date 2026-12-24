"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import AppShell from "@/components/AppShell";
import Projects from "./Projects";

type Doc = {
  id: string;
  filename: string;
  size_bytes: number | null;
  status: "processing" | "ready" | "failed";
  error: string | null;
  chunk_count: number;
  current_version: number;
  created_at: string;
};

const kb = (bytes: number | null) =>
  bytes === null ? "" : `${Math.max(1, Math.round(bytes / 1024))} KB`;

export default function DocumentsPage() {
  const { user } = useAuth();
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [label, setLabel] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      setDocs(await api("/api/documents"));
      setLoadError(null);
    } catch (e) {
      setLoadError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    // Deferred so state is not set synchronously inside the effect body.
    const timer = setTimeout(refresh, 0);
    return () => clearTimeout(timer);
  }, [user, refresh]);

  // While anything is still processing, check again every 3 seconds.
  const anyProcessing = docs?.some((d) => d.status === "processing") ?? false;
  useEffect(() => {
    if (!anyProcessing) return;
    const timer = setInterval(refresh, 3000);
    return () => clearInterval(timer);
  }, [anyProcessing, refresh]);

  const upload = async (file: File) => {
    setUploading(true);
    setMessage(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("label", label);
      await api("/api/documents", "POST", form);
      setLabel("");
      await refresh();
    } catch (e) {
      setMessage((e as Error).message);
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  };

  const remove = async (doc: Doc) => {
    if (!confirm(`Delete "${doc.filename}"? This cannot be undone.`)) return;
    setMessage(null);
    try {
      await api(`/api/documents/${doc.id}`, "DELETE");
    } catch (e) {
      setMessage((e as Error).message);
    }
    await refresh();
  };

  return (
    <AppShell>
      <header className="border-b p-4">
        <h1 className="text-xl font-bold">Documents</h1>
        <p className="text-sm text-muted-foreground">
          Upload PDF, DOCX, TXT, MD or RST files (up to 10 MB), then choose
          &ldquo;My guides&rdquo; in a chat. Open a document to
          add a newer version and see what changed.
        </p>
      </header>

      <div className="space-y-4 p-4">
        <Projects changed={refresh} />
        <h2 className="font-bold">Your documents</h2>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <input
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            maxLength={60}
            placeholder="Release, e.g. v1.5 (optional)"
            aria-label="Release name"
            className="w-60 rounded border px-2 py-1"
          />
          <input
            ref={fileInput}
            type="file"
            accept=".pdf,.docx,.txt,.md,.mdx,.rst"
            disabled={uploading}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) upload(file);
            }}
            aria-label="Upload a document"
          />
          {uploading && <span className="ml-2 text-muted-foreground">Uploading...</span>}
        </div>

        {[message, loadError].map(
          (text) =>
            text && (
              <p key={text} role="alert" className="text-wrong">
                {text}
              </p>
            )
        )}
        {docs === null && !loadError && (
          <p className="text-muted-foreground">Loading documents...</p>
        )}
        {docs?.length === 0 && (
          <p className="text-muted-foreground">No documents yet.</p>
        )}

        {docs && docs.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-muted-foreground">
                <tr>
                  <th className="py-1">File</th>
                  <th>Size</th>
                  <th>Status</th>
                  <th>Version</th>
                  <th>Sections</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {docs.map((d) => (
                  <tr key={d.id} className="border-t align-top">
                    <td className="py-1 pr-2 break-all">
                      {d.status === "ready" ? (
                        <Link href={`/documents/${d.id}`} className="underline">
                          {d.filename}
                        </Link>
                      ) : (
                        d.filename
                      )}
                    </td>
                    <td>{kb(d.size_bytes)}</td>
                    <td
                      className={
                        d.status === "failed"
                          ? "text-wrong"
                          : d.status === "processing"
                            ? "text-unsure"
                            : ""
                      }
                    >
                      {d.status}
                      {d.error && (
                        <p className="text-xs text-wrong">{d.error}</p>
                      )}
                    </td>
                    <td>{d.status === "ready" ? d.current_version : ""}</td>
                    <td>{d.status === "ready" ? d.chunk_count : ""}</td>
                    <td>
                      <button
                        onClick={() => remove(d)}
                        className="underline text-muted-foreground"
                      >
                        Delete
                      </button>
                    </td>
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
