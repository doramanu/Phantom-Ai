"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useParams } from "next/navigation";
import { supabase } from "@/lib/supabase";
import { useAuth } from "@/context/AuthContext";

type Conversation = {
  id: string;
  title: string;
  updated_at: string;
};

export default function Sidebar() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const router = useRouter();
  const params = useParams();
  const { signOut } = useAuth();
  const activeId = params?.conversationId as string | undefined;

  const loadConversations = useCallback(async () => {
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;

    const res = await fetch(
      `${process.env.NEXT_PUBLIC_API_URL}/api/conversations`,
      { headers: { Authorization: `Bearer ${token}` } }
    );
    const list = await res.json();
    setConversations(list);
    setLoadingList(false);
  }, []);

  useEffect(() => {
    // Defer so state is never set synchronously inside the effect body.
    const timer = setTimeout(loadConversations, 0);
    return () => clearTimeout(timer);
  }, [loadConversations]);

  const startNewChat = async () => {
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;

    const res = await fetch(
      `${process.env.NEXT_PUBLIC_API_URL}/api/conversations`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      }
    );
    const conversation = await res.json();
    await loadConversations();
    router.push(`/chat/${conversation.id}`);
  };

  return (
    <aside className="w-64 border-r flex flex-col h-screen">
      <div className="p-4 border-b">
        <button
          onClick={startNewChat}
          className="w-full rounded bg-black px-3 py-2 text-white text-sm"
        >
          + New Chat
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {loadingList && (
          <p className="text-sm text-gray-400 p-2">Loading...</p>
        )}
        {conversations.map((conv) => (
          <button
            key={conv.id}
            onClick={() => router.push(`/chat/${conv.id}`)}
            className={`w-full text-left rounded px-3 py-2 text-sm truncate ${
              activeId === conv.id ? "bg-gray-200" : "hover:bg-gray-100"
            }`}
          >
            {conv.title}
          </button>
        ))}
      </div>

      <div className="p-4 border-t space-y-2">
        <button
          onClick={() => router.push("/documents")}
          className="block text-sm underline"
        >
          Documents
        </button>
        <button
          onClick={() => router.push("/report")}
          className="block text-sm underline"
        >
          Report
        </button>
        <button
          onClick={() => router.push("/voice")}
          className="block text-sm underline"
        >
          Ask Phantom
        </button>
        <button
          onClick={() => router.push("/memory")}
          className="block text-sm underline"
        >
          Memory
        </button>
        <button
          onClick={() => router.push("/traces")}
          className="block text-sm underline"
        >
          Traces
        </button>
        <button
          onClick={() => router.push("/usage")}
          className="block text-sm underline"
        >
          Usage
        </button>
        <button onClick={signOut} className="text-sm underline">
          Sign out
        </button>
      </div>
    </aside>
  );
}
