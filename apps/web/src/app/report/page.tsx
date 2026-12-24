"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { plainName } from "@/lib/packages";
import { supabase } from "@/lib/supabase";
import Sidebar from "@/components/Sidebar";

type Job = {
  id: string;
  document_id: string;
  package: string;
  old_release: string;
  new_release: string;
  stage: "check" | "tests" | "fixes" | "done";
  status: "waiting" | "working" | "done" | "failed";
  run_after: string;
  note: string | null;
  releases: number;
  without_note: number;
  summary: {
    checked: number;
    wrong: number;
    unsure: number;
    confirmed: number;
    fixes: number;
    untested: string | null;
    cut?: boolean;
  } | null;
  finished_at: string | null;
  read_at: string | null;
  documents: { filename: string } | null;
};

const DOING = {
  check: "checking the statements",
  tests: "testing the alarms",
  fixes: "writing fixes",
  done: "finishing",
};

const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;
const alarms = (job: Job) => (job.summary?.wrong ?? 0) + (job.summary?.unsure ?? 0);

async function request(path: string, method = "GET") {
  const { data } = await supabase.auth.getSession();
  const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL}/api/report${path}`, {
    method,
    headers: { Authorization: `Bearer ${data.session?.access_token}` },
  });
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new Error(body?.detail ?? "Something went wrong.");
  return body;
}

function JobCard({ job, act }: { job: Job; act: (path: string) => void }) {
  const { summary: s } = job;
  const open = job.status === "waiting" || job.status === "working";
  return (
    <li className="space-y-1 rounded border p-3 text-sm break-words">
      <p className="font-medium">
        <Link href={`/documents/${job.document_id}`} className="underline">
          {job.documents?.filename ?? "Document"}
        </Link>
      </p>
      <p className="text-gray-500">
        {plainName(job.package)} {job.old_release} to {job.new_release}
        {job.finished_at && `, ${new Date(job.finished_at).toLocaleString()}`}
      </p>
      {s && (
        <>
          <p>
            {many(s.checked, "statement")} checked: {s.wrong} now wrong, {s.unsure} to
            look at.
          </p>
          {alarms(job) > 0 && (
            <p>
              {s.confirmed} confirmed by a test, {many(s.fixes, "fix", "fixes")} ready to
              read.
            </p>
          )}
          {s.untested && (
            <p className="text-amber-700">The alarms were not tested. {s.untested}</p>
          )}
        </>
      )}
      {open && (
        <p>
          {job.status === "working" ? "Now " : "Next: "}
          {DOING[job.stage]}
          {job.status === "waiting" &&
            new Date(job.run_after) > new Date() &&
            `, after ${new Date(job.run_after).toLocaleString()}`}
          .
        </p>
      )}
      {s?.cut && (
        <p className="text-amber-700">
          The release note is very long. Only its first 20,000 characters were read.
        </p>
      )}
      {s && job.without_note > 0 && (
        <p className="text-amber-700">
          {job.without_note} of {job.releases} releases have no note on GitHub, so what
          they changed was not checked.
        </p>
      )}
      {job.note && <p className="text-amber-700">{job.note}</p>}
      <div className="flex gap-3 text-xs">
        {job.status === "failed" && (
          <button onClick={() => act(`/${job.id}/retry`)} className="underline">
            Try again
          </button>
        )}
        {!open && !job.read_at && (
          <button onClick={() => act(`/${job.id}/read`)} className="underline">
            Mark as read
          </button>
        )}
      </div>
    </li>
  );
}

export default function ReportPage() {
  const { user, loading } = useAuth();
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [byItself, setByItself] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await request("");
      setJobs(body.jobs);
      setByItself(body.by_itself);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  const working = jobs?.some((j) => j.status === "working") ?? false;
  useEffect(() => {
    if (!user) return;
    const first = setTimeout(load, 0);
    const timer = setInterval(load, working ? 5000 : 60000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [user, load, working]);

  const act = async (path: string) => {
    setError(null);
    try {
      await request(path, "POST");
      await load();
    } catch (e) {
      setError((e as Error).message);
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

  const all = jobs ?? [];
  const open = all.filter((j) => j.status === "waiting" || j.status === "working");
  const unread = all.filter((j) => !open.includes(j) && !j.read_at);
  const needsYou = unread.filter((j) => j.status === "failed" || alarms(j) > 0);
  const groups = [
    { title: "Needs you", jobs: needsYou },
    { title: "In progress", jobs: open },
    { title: "No problem found", jobs: unread.filter((j) => !needsYou.includes(j)) },
    { title: "Read", jobs: all.filter((j) => !open.includes(j) && j.read_at) },
  ];

  return (
    <div className="flex h-screen">
      <Sidebar />
      <main className="min-w-0 flex-1 overflow-y-auto">
        <header className="border-b p-4">
          <h1 className="text-xl font-bold">Report</h1>
          <p className="text-sm text-gray-500">
            What Phantom did by itself. Nothing is published without your approval.
          </p>
        </header>
        <div className="max-w-3xl space-y-6 p-4">
          {error && (
            <p role="alert" className="text-sm text-red-600">
              {error}
            </p>
          )}
          {!jobs && !error && <p className="text-sm text-gray-400">Loading...</p>}
          {jobs && (
            <p>
              {needsYou.length > 0
                ? `${many(needsYou.length, "guide needs", "guides need")} you.`
                : "Nothing needs you right now."}
            </p>
          )}
          {jobs && !byItself && (
            <p className="text-sm text-amber-700">
              Phantom does not work by itself yet (NIGHT_WORK is off in the API settings).
            </p>
          )}
          {jobs?.length === 0 && (
            <p className="text-sm text-gray-500">
              No work yet. Open a <Link href="/documents" className="underline">document</Link>{" "}
              and choose a package to watch.
            </p>
          )}
          {groups.map(
            (g) =>
              g.jobs.length > 0 && (
                <section key={g.title} className="space-y-2">
                  <h2 className="font-bold">
                    {g.title} ({g.jobs.length})
                  </h2>
                  <ul className="space-y-2">
                    {g.jobs.map((j) => (
                      <JobCard key={j.id} job={j} act={act} />
                    ))}
                  </ul>
                </section>
              )
          )}
        </div>
      </main>
    </div>
  );
}
