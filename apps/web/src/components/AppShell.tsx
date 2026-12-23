"use client";

import Link from "next/link";
import Sidebar from "@/components/Sidebar";
import { useAuth } from "@/context/AuthContext";

/** The menu and one page beside it. `flush`: the page scrolls and spaces itself. */
export function Frame({ children, flush }: { children: React.ReactNode; flush?: boolean }) {
  return (
    <div className="flex h-dvh flex-col md:flex-row">
      <Sidebar />
      <main className={flush ? "flex min-h-0 min-w-0 flex-1 flex-col" : "min-w-0 flex-1 overflow-y-auto"}>
        {children}
      </main>
    </div>
  );
}

/** For pages that need a login. */
export default function AppShell(props: { children: React.ReactNode; flush?: boolean }) {
  const { user, loading } = useAuth();
  if (loading) return <main className="p-8 text-muted-foreground">Loading...</main>;
  if (!user) {
    return (
      <main className="flex min-h-dvh flex-col items-center justify-center gap-4 p-6 text-center">
        <p>You are signed out. Sign in to see this page.</p>
        <Link href="/login" className="rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground">
          Sign in
        </Link>
      </main>
    );
  }
  return <Frame {...props} />;
}
