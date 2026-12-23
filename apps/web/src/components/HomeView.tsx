import Link from "next/link";
import ReleaseLine, { type ReleaseTest } from "@/components/ReleaseLine";
import { Words, type Word } from "@/app/documents/[documentId]/Words";
import { plainName } from "@/lib/packages";

export type Problem = {
  id: string;
  document_id: string;
  guide: string;
  sentence: string;
  verdict: "wrong" | "unsure";
  against: string;
  quote: string | null;
  reason: string | null;
  test: ReleaseTest | null;
  words: Word[] | null;
};
export type Guide = {
  id: string;
  name: string;
  watched_package: string | null;
  last_check: { against: string; on: string } | null;
  open_problems: number;
};
export type HomeData = {
  problems: Problem[];
  count: number;
  wrong: number;
  in_review: { guide: string; url: string }[];
  guides: Guide[];
  working: number;
  stopped: {
    id: string;
    document_id: string;
    guide: string | null;
    package: string;
    new_release: string;
    note: string | null;
  }[];
  looked_at: string | null;
  by_itself: boolean;
};

const LONG = 420; // a longer correction is read on the guide's page
const SHOWN = 5;
const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;
const link = "underline underline-offset-4 decoration-input hover:decoration-current";
const primary =
  "inline-block rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90";

function headline({ count, wrong, guides }: HomeData) {
  if (guides.length === 0) return "Give Phantom a guide to look after.";
  if (count === 0) return "Nothing needs you right now.";
  const maybe = count - wrong;
  if (!wrong) return `${many(maybe, "sentence")} in your guides may be out of date.`;
  const first = `${many(wrong, "sentence")} in your guides ${wrong === 1 ? "is" : "are"} wrong`;
  return maybe ? `${first}, and ${maybe} may be.` : `${first}.`;
}

function ago(time: string) {
  const minutes = Math.round((Date.now() - new Date(time).getTime()) / 60_000);
  if (minutes < 2) return "just now";
  if (minutes < 60) return `${minutes} minutes ago`;
  if (minutes < 48 * 60) return many(Math.round(minutes / 60), "hour") + " ago";
  return many(Math.round(minutes / 1440), "day") + " ago";
}

function ProblemCard({ problem: p }: { problem: Problem }) {
  const short = p.words && p.words.reduce((n, w) => n + w.text.length, 0) <= LONG;
  return (
    <li className="space-y-4 rounded-lg border bg-card p-5 sm:p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-sm">
        <Link href={`/documents/${p.document_id}`} className="font-medium break-all hover:underline">
          {p.guide}
        </Link>
        <span className={p.verdict === "wrong" ? "text-wrong" : "text-unsure"}>
          {p.verdict === "wrong" ? "Wrong now" : "May be wrong"}
        </span>
      </div>
      <blockquote className="font-quote text-xl leading-relaxed break-words whitespace-pre-line">
        {short ? <Words words={p.words!} /> : p.sentence}
      </blockquote>
      <ReleaseLine test={p.test} />
      {(p.quote || p.reason) && (
        <p className="text-sm break-words text-muted-foreground">
          {p.quote ? `The notes for ${p.against} say: ` : "Why: "}
          <span className="text-foreground">{p.quote ? `“${p.quote}”` : p.reason}</span>
        </p>
      )}
      <Link href={`/documents/${p.document_id}`} className={primary}>
        {p.words ? "Review the correction" : "Look at this sentence"}
      </Link>
    </li>
  );
}

function Start() {
  const steps = [
    ["Choose a guide", "Follow the guides of a GitHub project, or upload a file."],
    ["Say what it is about", "Name the package, such as httpx or express, and the release the guide is right for."],
    ["Leave the rest to Phantom", "It reads every new release and tells you here when a sentence is no longer true."],
  ];
  return (
    <section className="space-y-6">
      <ol className="space-y-5">
        {steps.map(([title, text], i) => (
          <li key={title} className="flex gap-4">
            <span className="font-mono text-muted-foreground">{i + 1}</span>
            <div>
              <h2 className="font-medium">{title}</h2>
              <p className="text-muted-foreground">{text}</p>
            </div>
          </li>
        ))}
      </ol>
      <Link href="/documents" className={primary}>
        Choose a guide
      </Link>
    </section>
  );
}

function GuideList({ guides }: { guides: Guide[] }) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Your guides</h2>
      <ul className="divide-y border-y">
        {guides.map((g) => (
          <li key={g.id} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 py-3">
            <Link href={`/documents/${g.id}`} className="font-medium break-all hover:underline">
              {g.name}
            </Link>
            <span className="text-sm text-muted-foreground">
              {g.open_problems > 0 && (
                <span className="text-wrong">{many(g.open_problems, "problem")}, </span>
              )}
              {g.last_check
                ? `checked against ${g.last_check.against}`
                : g.watched_package
                  ? `watching ${plainName(g.watched_package)}, no new release yet`
                  : "never checked"}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The first page: what needs the user, and nothing they have to look for. */
export default function HomeView({ data }: { data: HomeData }) {
  const { problems, guides, stopped, in_review: inReview } = data;
  const status = [
    data.working > 0 && `Phantom is working on ${many(data.working, "guide")} now.`,
    data.looked_at && `It last looked for new releases ${ago(data.looked_at)}.`,
    guides.length > 0 &&
      !data.by_itself &&
      "It does not look by itself yet, because NIGHT_WORK is off in the API settings.",
  ].filter(Boolean);

  return (
    <div className="mx-auto max-w-3xl space-y-10 px-4 py-8 sm:px-8 sm:py-14">
      <header className="space-y-3">
        <h1 className="max-w-2xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
          {headline(data)}
        </h1>
        {status.length > 0 && <p className="text-muted-foreground">{status.join(" ")}</p>}
      </header>

      {guides.length === 0 && <Start />}

      {problems.length > 0 && (
        <section aria-label="What needs you" className="space-y-4">
          <ul className="space-y-4">
            {problems.slice(0, SHOWN).map((p) => (
              <ProblemCard key={p.id} problem={p} />
            ))}
          </ul>
          {data.count > SHOWN && (
            <p>
              <Link href="/report" className={link}>
                See the other {data.count - SHOWN} in the report
              </Link>
            </p>
          )}
        </section>
      )}

      {stopped.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Work that stopped</h2>
          <ul className="space-y-2">
            {stopped.map((job) => (
              <li key={job.id} className="rounded-lg bg-unsure-soft p-4 text-sm break-words">
                <p>
                  <span className="font-medium">{job.guide ?? "A guide"}</span>, up to{" "}
                  {plainName(job.package)} {job.new_release}
                </p>
                <p className="text-unsure">{job.note ?? "It stopped early."}</p>
              </li>
            ))}
          </ul>
          <Link href="/report" className={link}>
            Try again in the report
          </Link>
        </section>
      )}

      {inReview.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Waiting on GitHub</h2>
          <ul className="space-y-1">
            {inReview.map((r) => (
              <li key={r.url}>
                <a href={r.url} target="_blank" rel="noreferrer" className={link}>
                  Draft pull request for {r.guide}
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {guides.length > 0 && <GuideList guides={guides} />}
    </div>
  );
}
