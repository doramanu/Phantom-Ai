"use client";

import { useAuth } from "@/context/AuthContext";
import Sidebar from "@/components/Sidebar";
import { Talk } from "./Talk";

export default function VoicePage() {
  const { user, loading } = useAuth();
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
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="border-b p-4">
          <h1 className="text-xl font-bold">Ask Phantom</h1>
          <p className="text-sm text-gray-500">
            It only reads the report out. Approving a fix stays a click on the
            guide&apos;s page.
          </p>
        </header>
        <Talk />
      </main>
    </div>
  );
}
