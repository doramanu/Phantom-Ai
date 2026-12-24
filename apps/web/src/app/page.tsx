"use client";

import { useCallback, useEffect, useState } from "react";
import AppShell from "@/components/AppShell";
import HomeView, { type HomeData } from "@/components/HomeView";
import { Loading, Notice } from "@/components/kit";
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
        <div className="mx-auto w-full max-w-6xl px-5 pt-8 sm:px-8">
          <Notice>{error}</Notice>
        </div>
      )}
      {data ? (
        <HomeView data={data} />
      ) : (
        !error && (
          <div className="flex min-h-full items-center justify-center">
            <Loading />
          </div>
        )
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
