"use client";

import { useEffect, useRef } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { supabase } from "@/lib/supabase";

export default function ChatIndexPage() {
  const { user, loading } = useAuth();
  const router = useRouter();
  // React runs effects twice in development; create only one conversation.
  const started = useRef(false);

  useEffect(() => {
    if (loading || !user || started.current) return;
    started.current = true;

    const createAndRedirect = async () => {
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
      router.replace(`/chat/${conversation.id}`);
    };

    createAndRedirect();
  }, [user, loading, router]);

  return <main className="p-8">Starting a new chat...</main>;
}
