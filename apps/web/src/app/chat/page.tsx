"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/context/AuthContext";
import { supabase } from "@/lib/supabase";

export default function ChatIndexPage() {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading || !user) return;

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
