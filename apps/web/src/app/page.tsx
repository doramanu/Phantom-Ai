"use client";

import { useCallback, useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import HomeView, { type HomeData } from "@/components/HomeView";
import Landing from "@/components/Landing";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";

function Home() {
  const [data, setData] = useState<HomeData | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api("/api/home"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  const working = !!data?.working;
  useEffect(() => {
    const first = setTimeout(load, 0);
    const timer = setInterval(load, working ? 10_000 : 60_000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [load, working]);

  return (
    <>
      {error && (
        <p role="alert" className="m-4 rounded-md bg-wrong-soft p-3 text-sm text-wrong">
          {error}
        </p>
      )}
      {data ? (
        <HomeView data={data} />
      ) : (
        !error && <p className="p-8 text-muted-foreground">Loading...</p>
      )}
    </>
  );
}

export default function HomePage() {
  const { user, loading } = useAuth();
  if (!loading && !user) return <Landing />;
  return (
    <AppShell>
      <Home />
    </AppShell>
  );
}
