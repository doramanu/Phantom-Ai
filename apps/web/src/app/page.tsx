"use client";

import Link from "next/link";
import { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { supabase } from "@/lib/supabase";

export default function Home() {
  const { user, loading, signOut } = useAuth();
  const [meResult, setMeResult] = useState<string>("");

  const testProtectedRoute = async () => {
    const { data } = await supabase.auth.getSession();
    const token = data.session?.access_token;

    if (!token) {
      setMeResult("Not logged in -- no token to send");
      return;
    }

    const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const json = await res.json();
    setMeResult(JSON.stringify(json));
  };

  if (loading) {
    return <main className="p-8">Loading...</main>;
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4">
      <h1 className="text-4xl font-bold">Phantom AI</h1>

      {user ? (
        <>
          <p>Logged in as: {user.email}</p>
          <Link
            href="/chat"
            className="rounded bg-black px-4 py-2 text-white"
          >
            Open chat
          </Link>
          <button onClick={signOut} className="underline">
            Sign out
          </button>
        </>
      ) : (
        <div className="flex gap-4">
          <a href="/login" className="underline">
            Log in
          </a>
          <a href="/register" className="underline">
            Sign up
          </a>
        </div>
      )}

      <button
        onClick={testProtectedRoute}
        className="rounded bg-black px-4 py-2 text-white"
      >
        Test protected backend route
      </button>
      {meResult && <p className="font-mono text-sm">{meResult}</p>}
    </main>
  );
}
