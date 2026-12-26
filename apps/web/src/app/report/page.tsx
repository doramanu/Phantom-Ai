"use client";

import { ChevronDown } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import { plainName } from "@/lib/packages";
import AppShell from "@/components/AppShell";
import { Releases } from "@/components/GuideLine";
import { button, Loading, many, moment, Notice, Page, subtitle } from "@/components/kit";
import { cn } from "@/lib/utils";

type Job = {
  id: string;
  document_id: string;
  check_id: string;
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

const STAGES = [
  { stage: "check", label: "Check the guide" },
  { stage: "tests", label: "Test the alarms" },
  { stage: "fixes", label: "Write corrections" },
];
const alarms = (job: Job) => (job.summary?.wrong ?? 0) + (job.summary?.unsure ?? 0);
const isOpen = (job: Job) => job.status === "waiting" || job.status === "working";

/** Where the work is: done, going on, or still to come. */
function Progress({ job }: { job: Job }) {
  const at = STAGES.findIndex((s) => s.stage === job.stage);
  const now = at < 0 ? STAGES.length : at;
  const later = job.status === "waiting" && new Date(job.run_after) > new Date();
  return (
    <div className="space-y-3">
      <ol className="grid grid-cols-3 gap-1.5 text-sm">
        {STAGES.map(({ stage, label }, i) => (
          <li key={stage} aria-current={i === now ? "step" : undefined} className="space-y-2">
            <span
              aria-hidden
              className={cn(
                "block h-0.5 rounded-full",
                i < now ? "bg-foreground" : i === now ? "breathing bg-fix" : "bg-input"
              )}
            />
            <span className={i === now ? undefined : "text-muted-foreground"}>{label}</span>
          </li>
        ))}
      </ol>
      {later && (
        <p className="text-sm text-muted-foreground">Goes on after {moment(job.run_after)}.</p>
      )}
    </div>
  );
}

function JobCard({ job, act }: { job: Job; act: (path: string) => void }) {
  const { summary: s } = job;
  const place = `/documents/${job.document_id}?check=${job.check_id}`;
  const found = alarms(job) > 0;
  const notes = [
    s?.untested && `The alarms were not tested. ${s.untested}`,
    s?.cut && "The release note is very long. Only its first 20,000 characters were read.",
    s &&
      job.without_note > 0 &&
      `${job.without_note} of ${many(job.releases, "release")} ${job.without_note === 1 ? "has" : "have"} no note on GitHub, so what changed there was not checked.`,
    job.note,
  ].filter(Boolean);
  return (
    <li className="pane space-y-5 p-6 break-words sm:p-8">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <Link href={place} className="font-medium underline-offset-4 hover:underline">
          {job.documents?.filename ?? "Guide"}
        </Link>
        {job.finished_at && (
          <time dateTime={job.finished_at} className="text-sm text-muted-foreground">
            {moment(job.finished_at)}
          </time>
        )}
      </div>
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="font-mono text-sm text-muted-foreground">{plainName(job.package)}</span>
        <Releases from={job.old_release} to={job.new_release} />
      </p>
      {s && (
        <div className="space-y-1">
          <p className="text-xl font-medium tracking-tight">
            {!found && "Every statement still holds."}
            {s.wrong > 0 && <span className="text-wrong">{s.wrong} wrong now</span>}
            {s.wrong > 0 && s.unsure > 0 && ", "}
            {s.unsure > 0 && <span className="text-unsure">{s.unsure} to look at</span>}
          </p>
          <p className="text-sm text-muted-foreground">
            {many(s.checked, "statement")} checked
            {found &&
              `, ${s.confirmed} confirmed by a test, ${many(s.fixes, "correction")} ready to read`}
            .
          </p>
        </div>
      )}
      {isOpen(job) && <Progress job={job} />}
      {notes.length > 0 && (
        <ul className="space-y-1 text-sm text-unsure">
          {notes.map((note) => (
            <li key={note as string}>{note}</li>
          ))}
        </ul>
      )}
      {!isOpen(job) && (job.status === "failed" || !job.read_at || found) && (
        <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
          {job.status === "failed" ? (
            <button onClick={() => act(`/${job.id}/retry`)} className={button.main}>
              Try again
            </button>
          ) : (
            found && (
              <Link href={place} className={job.read_at ? button.soft : button.main}>
                Review them
              </Link>
            )
          )}
          {!job.read_at && (
            <button onClick={() => act(`/${job.id}/read`)} className={button.text}>
              Mark as read
            </button>
          )}
        </div>
      )}
    </li>
  );
}

export default function ReportPage() {
  const { user } = useAuth();
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [decided, setDecided] = useState({ right: 0, false: 0 });
  const [byItself, setByItself] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const body = await api("/api/report");
      setJobs(body.jobs);
      setDecided(body.decided);
      setByItself(body.by_itself);
      setError(null);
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
      await api(`/api/report${path}`, "POST");
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  const all = jobs ?? [];
  const opinions = decided.right + decided.false;
  const open = all.filter(isOpen);
  const unread = all.filter((j) => !isOpen(j) && !j.read_at);
  const needsYou = unread.filter((j) => j.status === "failed" || alarms(j) > 0);
  const read = all.filter((j) => !isOpen(j) && j.read_at);
  const groups = [
    { title: "Needs you", jobs: needsYou },
    { title: "In progress", jobs: open },
    { title: "Nothing wrong", jobs: unread.filter((j) => !needsYou.includes(j)) },
  ];
  const title = !jobs
    ? "Report"
    : needsYou.length > 0
      ? `${many(needsYou.length, "result needs", "results need")} you.`
      : open.length > 0
        ? "Phantom is working on it."
        : "Nothing needs you right now.";

  return (
    <AppShell>
      <Page
        title={title}
        intro="What Phantom did by itself. Nothing is published without your approval."
      >
        <div className="max-w-4xl space-y-12">
          <Notice>{error}</Notice>
          {!jobs && !error && <Loading>Fetching the report...</Loading>}
          {jobs && !byItself && (
            <Notice kind="unsure">
              Phantom does not work by itself yet (NIGHT_WORK is off in the API settings).
            </Notice>
          )}
          {jobs?.length === 0 && (
            <div className="pane space-y-5 p-6 sm:p-8">
              <p className="max-w-xl text-muted-foreground">
                No work yet. Open a guide, go to Watch and name the package it is about. Phantom
                then checks every new release and tells you here.
              </p>
              <Link href="/documents" className={button.main}>
                Choose a guide
              </Link>
            </div>
          )}
          {opinions > 0 && (
            <div className="space-y-1">
              <p className="text-xl font-medium tracking-tight">
                {decided.right} of {many(opinions, "alarm")} right
              </p>
              <p className="max-w-xl text-sm text-muted-foreground">
                Counted from your decisions: right when you approved the correction, false when you
                marked a false alarm. Alarms you have not decided on are left out.
              </p>
            </div>
          )}
          {groups.map(
            (g) =>
              g.jobs.length > 0 && (
                <section key={g.title} className="space-y-4">
                  <h2 className={subtitle}>{g.title}</h2>
                  <ul className="space-y-4">
                    {g.jobs.map((j) => (
                      <JobCard key={j.id} job={j} act={act} />
                    ))}
                  </ul>
                </section>
              )
          )}
          {read.length > 0 && (
            <details className="group space-y-4">
              <summary className="flex w-fit items-center gap-2 text-muted-foreground hover:text-foreground">
                {many(read.length, "result")} you have read
                <ChevronDown
                  className="size-4 transition-transform group-open:rotate-180"
                  aria-hidden
                />
              </summary>
              <ul className="space-y-4">
                {read.map((j) => (
                  <JobCard key={j.id} job={j} act={act} />
                ))}
              </ul>
            </details>
          )}
        </div>
      </Page>
    </AppShell>
  );
}
