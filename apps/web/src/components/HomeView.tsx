import { ArrowUp, ChevronRight } from "lucide-react";
import Link from "next/link";
import Orb from "@/components/Orb";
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
const title = "text-lg font-semibold tracking-tight";
const link = "underline underline-offset-4 decoration-input hover:decoration-current";
const primary =
  "inline-block rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground hover:opacity-85";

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

function Verdict({ verdict }: { verdict: Problem["verdict"] }) {
  const wrong = verdict === "wrong";
  return (
    <span className={`shrink-0 text-sm ${wrong ? "text-wrong" : "text-unsure"}`}>
      {wrong ? "Wrong now" : "May be wrong"}
    </span>
  );
}

/** The surest problem, with its proof. */
function FirstProblem({ problem: p }: { problem: Problem }) {
  const short = p.words && p.words.reduce((n, w) => n + w.text.length, 0) <= LONG;
  return (
    <article className="space-y-6 rounded-3xl border bg-card p-6 shadow-[0_1px_2px_rgb(0_0_0/0.04),0_12px_32px_-12px_rgb(0_0_0/0.10)] sm:p-8">
      <header className="flex items-baseline justify-between gap-4">
        <span className="min-w-0 text-sm break-all text-muted-foreground">{p.guide}</span>
        <Verdict verdict={p.verdict} />
      </header>
      <blockquote className="text-xl leading-relaxed font-medium tracking-[-0.01em] break-words whitespace-pre-line sm:text-[22px]">
        {short ? <Words words={p.words!} /> : p.sentence}
      </blockquote>
      <ReleaseLine test={p.test} />
      {(p.quote || p.reason) && (
        <p className="text-sm leading-relaxed break-words text-muted-foreground">
          {p.quote ? `The notes for ${p.against} say: ` : "Why: "}
          <span className="text-foreground">{p.quote ? `“${p.quote}”` : p.reason}</span>
        </p>
      )}
      <Link href={`/documents/${p.document_id}`} className={primary}>
        {p.words ? "Review the correction" : "Look at this sentence"}
      </Link>
    </article>
  );
}

const rows = "divide-y overflow-hidden rounded-3xl border bg-card";
const rowLink = "flex items-center gap-4 px-5 py-4 hover:bg-muted sm:px-6";

function ProblemRow({ problem: p }: { problem: Problem }) {
  return (
    <li>
      <Link href={`/documents/${p.document_id}`} className={rowLink}>
        <span className="min-w-0 flex-1">
          <span className="line-clamp-2 font-medium">{p.sentence}</span>
          <span className="mt-0.5 block text-sm break-all text-muted-foreground">
            {p.guide}
            {p.test?.outcome === "changed" && `, wrong since ${p.test.first_wrong}`}
          </span>
        </span>
        <Verdict verdict={p.verdict} />
        <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      </Link>
    </li>
  );
}

function AskBar() {
  return (
    <form action="/voice" className="relative">
      <Orb className="pointer-events-none absolute top-1/2 left-5 size-5 -translate-y-1/2" />
      <input
        name="q"
        required
        maxLength={300}
        autoComplete="off"
        aria-label="Ask Phantom"
        placeholder="Ask Phantom what changed"
        className="w-full rounded-full border bg-card py-4 pr-16 pl-14 text-base shadow-[0_1px_2px_rgb(0_0_0/0.04),0_8px_24px_-12px_rgb(0_0_0/0.12)] placeholder:text-muted-foreground"
      />
      <button
        aria-label="Ask"
        className="absolute top-1/2 right-2.5 flex size-10 -translate-y-1/2 items-center justify-center rounded-full bg-primary text-primary-foreground hover:opacity-85"
      >
        <ArrowUp className="size-[18px]" aria-hidden />
      </button>
    </form>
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
    <section className="space-y-4">
      <h2 className={title}>Your guides</h2>
      <ul className={rows}>
        {guides.map((g) => (
          <li key={g.id}>
            <Link href={`/documents/${g.id}`} className={rowLink}>
              <span className="min-w-0 flex-1">
                <span className="block font-medium break-all">{g.name}</span>
                <span className="block text-sm text-muted-foreground">
                  {g.last_check
                    ? `Checked against ${g.last_check.against}`
                    : g.watched_package
                      ? `Watching ${plainName(g.watched_package)}, no new release yet`
                      : "Never checked"}
                </span>
              </span>
              {g.open_problems > 0 && (
                <span className="shrink-0 text-sm text-wrong">
                  {many(g.open_problems, "problem")}
                </span>
              )}
              <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
            </Link>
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
    <div className="mx-auto max-w-3xl space-y-12 px-5 py-10 sm:px-8 sm:py-20">
      <header className="space-y-3">
        <h1 className="max-w-2xl text-[34px] leading-[1.1] font-semibold tracking-[-0.03em] text-balance sm:text-5xl">
          {headline(data)}
        </h1>
        {status.length > 0 && <p className="text-[17px] text-muted-foreground">{status.join(" ")}</p>}
      </header>

      {guides.length === 0 ? <Start /> : <AskBar />}

      {problems.length > 0 && (
        <section aria-label="What needs you" className="space-y-4">
          <FirstProblem problem={problems[0]} />
          {problems.length > 1 && (
            <ul className={rows}>
              {problems.slice(1, SHOWN).map((p) => (
                <ProblemRow key={p.id} problem={p} />
              ))}
            </ul>
          )}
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
          <h2 className={title}>Work that stopped</h2>
          <ul className="space-y-2">
            {stopped.map((job) => (
              <li key={job.id} className="rounded-3xl bg-muted px-6 py-5 text-sm break-words">
                <p>
                  <span className="font-medium">{job.guide ?? "A guide"}</span>, up to{" "}
                  {plainName(job.package)} {job.new_release}
                </p>
                <p className="mt-1 text-muted-foreground">{job.note ?? "It stopped early."}</p>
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
          <h2 className={title}>Waiting on GitHub</h2>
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
