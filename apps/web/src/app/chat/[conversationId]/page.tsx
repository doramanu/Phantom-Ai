"use client";

import { useState, useRef, useEffect } from "react";
import { useParams } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { supabase } from "@/lib/supabase";
import Sidebar from "@/components/Sidebar";
import MessageContent from "@/components/MessageContent";

type Source = {
  n: number;
  document_id: string;
  filename: string;
  page: number | null;
  snippet: string;
};

type Message = {
  role: "user" | "assistant";
  content: string;
  sources?: Source[];
};

// The API sends citations in a base64 JSON header so they arrive before the text.
function parseSources(header: string | null): Source[] | undefined {
  if (!header) return undefined;
  try {
    const bytes = Uint8Array.from(atob(header), (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return undefined;
  }
}

export default function ChatConversationPage() {
  const { user, loading } = useAuth();
  const params = useParams();
  const conversationId = params?.conversationId as string;

  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [useDocuments, setUseDocuments] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    if (!user || !conversationId) return;

    const loadHistory = async () => {
      setLoadingHistory(true);
      const { data } = await supabase.auth.getSession();
      const token = data.session?.access_token;

      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_URL}/api/conversations/${conversationId}/messages`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      const history = await res.json();
      setMessages(
        history.map(
          (m: {
            role: Message["role"];
            content: string;
            sources?: Source[] | null;
          }) => ({
            role: m.role,
            content: m.content,
            sources: m.sources ?? undefined,
          })
        )
      );
      setLoadingHistory(false);
    };

    loadHistory();
  }, [user, conversationId]);

  const sendMessage = async () => {
    if (!input.trim() || streaming) return;

    const userMessage: Message = { role: "user", content: input };
    const newMessages = [...messages, userMessage];
    setMessages(newMessages);
    setInput("");
    setStreaming(true);

    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;

    const assistantMessage: Message = { role: "assistant", content: "" };
    setMessages([...newMessages, assistantMessage]);

    try {
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          conversation_id: conversationId,
          messages: newMessages.map(({ role, content }) => ({ role, content })),
          use_documents: useDocuments,
        }),
      });

      if (!res.ok) {
        const detail = await res
          .json()
          .then((b) => b.detail as string)
          .catch(() => null);
        throw new Error(detail || "Something went wrong. Please try again.");
      }
      if (!res.body) throw new Error("No response body");

      const sources = parseSources(res.headers.get("X-Sources"));

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let accumulated = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        const chunk = decoder.decode(value, { stream: true });
        accumulated += chunk;

        setMessages((prev) => {
          const updated = [...prev];
          updated[updated.length - 1] = {
            role: "assistant",
            content: accumulated,
            sources,
          };
          return updated;
        });
      }
    } catch (err) {
      const message =
        err instanceof Error && err.message
          ? err.message
          : "Something went wrong. Please try again.";
      setMessages((prev) => {
        const updated = [...prev];
        updated[updated.length - 1] = {
          role: "assistant",
          content: message,
        };
        return updated;
      });
    } finally {
      setStreaming(false);
    }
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

      <main className="flex-1 flex flex-col">
        <header className="border-b p-4">
          <h1 className="text-xl font-bold">Phantom AI</h1>
        </header>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {loadingHistory && <p className="text-gray-400">Loading chat...</p>}
          {!loadingHistory &&
            messages.map((msg, i) => (
              <div
                key={i}
                className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[70%] rounded-lg p-3 ${
                    msg.role === "user"
                      ? "bg-black text-white"
                      : "bg-gray-100 text-black"
                  }`}
                >
                  {msg.content ? (
                    <MessageContent content={msg.content} />
                  ) : streaming && i === messages.length - 1 ? (
                    "..."
                  ) : (
                    ""
                  )}
                  {msg.sources && msg.sources.length > 0 && (
                    <details className="mt-2 border-t pt-2 text-xs text-gray-600">
                      <summary className="cursor-pointer">
                        Sources ({msg.sources.length})
                      </summary>
                      <ol className="mt-1 space-y-1">
                        {msg.sources.map((src) => (
                          <li key={src.n}>
                            <span className="font-semibold">[{src.n}]</span>{" "}
                            {src.filename}
                            {src.page ? `, page ${src.page}` : ""}
                            <p className="text-gray-500">{src.snippet}...</p>
                          </li>
                        ))}
                      </ol>
                    </details>
                  )}
                </div>
              </div>
            ))}
          <div ref={bottomRef} />
        </div>

        <label className="flex items-center gap-2 border-t px-4 pt-3 text-sm">
          <input
            type="checkbox"
            checked={useDocuments}
            onChange={(e) => setUseDocuments(e.target.checked)}
            disabled={streaming}
          />
          Answer from my documents{" "}
          <a href="/documents" className="underline text-gray-500">
            (manage)
          </a>
        </label>

        <div className="border-t p-4 flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && sendMessage()}
            placeholder="Message Phantom AI..."
            className="flex-1 rounded border p-2"
            disabled={streaming}
          />
          <button
            onClick={sendMessage}
            disabled={streaming}
            className="rounded bg-black px-4 py-2 text-white disabled:opacity-50"
          >
            Send
          </button>
        </div>
      </main>
    </div>
  );
}
