import { ArrowUp, ChevronRight } from "lucide-react";
import Link from "next/link";
import { Health } from "@/components/GuideLine";
import LivingOrb from "@/components/LivingOrb";
import ReleaseLine, { type ReleaseTest } from "@/components/ReleaseLine";
import Sentence, { Example } from "@/components/Sentence";
import { Words, type Word } from "@/app/documents/[documentId]/Words";
import { plainName } from "@/lib/packages";

export type Problem = {
  id: string;
  document_id: string;
  check_id: string;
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
  in_review: { guide: string; url: string; trouble: string | null }[];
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

/** The check that found it, at this sentence. */
const placeOf = (p: Problem) =>
  `/documents/${p.document_id}?check=${p.check_id}&sentence=${p.id}`;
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
    <article className="space-y-6 correcting pane p-6 sm:p-8">
      <header className="flex items-baseline justify-between gap-4">
        <span className="min-w-0 text-sm break-all text-muted-foreground">{p.guide}</span>
        <Verdict verdict={p.verdict} />
      </header>
      <blockquote className="text-[22px] leading-relaxed font-medium tracking-[-0.02em] break-words whitespace-pre-line sm:text-[28px] sm:leading-[1.45]">
        {short ? (
          <Words words={p.words!} />
        ) : p.sentence.startsWith(">>> ") ? (
          <Example>{p.sentence}</Example>
        ) : (
          <Sentence>{p.sentence}</Sentence>
        )}
      </blockquote>
      <ReleaseLine test={p.test} />
      {(p.quote || p.reason) && (
        <p className="text-sm leading-relaxed break-words text-muted-foreground">
          {p.quote ? `The notes for ${p.against} say: ` : "Why: "}
          <span className="text-foreground">{p.quote ? (
              <>
                &ldquo;<Sentence>{p.quote}</Sentence>&rdquo;
              </>
            ) : (
              <Sentence>{p.reason ?? ""}</Sentence>
            )}</span>
        </p>
      )}
      <Link href={placeOf(p)} className={primary}>
        {p.words ? "Review the correction" : "Look at this sentence"}
      </Link>
    </article>
  );
}

const rows = "divide-y pane overflow-hidden";
const rowLink = "flex items-center gap-4 px-5 py-4 hover:bg-muted sm:px-6";

function ProblemRow({ problem: p }: { problem: Problem }) {
  return (
    <li>
      <Link href={placeOf(p)} className={rowLink}>
        <span className="min-w-0 flex-1 space-y-1">
          <Verdict verdict={p.verdict} />
          <span className="line-clamp-3 block font-medium">
            {p.sentence.startsWith(">>> ") ? (
              <Example>{p.sentence}</Example>
            ) : (
              <Sentence>{p.sentence}</Sentence>
            )}
          </span>
          <span className="block text-sm break-all text-muted-foreground">
            {p.guide}
            {p.test?.outcome === "changed" && `, wrong since ${p.test.first_wrong}`}
          </span>
        </span>
        <ChevronRight className="size-4 shrink-0 text-muted-foreground" aria-hidden />
      </Link>
    </li>
  );
}

const QUESTIONS = ["What changed?", "Read the first problem", "Since which release?"];

function AskBar() {
  return (
    <div className="space-y-3">
      <form action="/voice" className="relative">
        <input
          name="q"
          required
          maxLength={300}
          autoComplete="off"
          aria-label="Ask Phantom"
          placeholder="Ask Phantom what changed"
          className="w-full rounded-full border bg-card/80 py-4 pr-16 pl-6 text-base backdrop-blur-sm placeholder:text-muted-foreground"
        />
        <button
          aria-label="Ask"
          className="absolute top-1/2 right-2.5 flex size-10 -translate-y-1/2 items-center justify-center rounded-full bg-primary text-primary-foreground hover:opacity-85"
        >
          <ArrowUp className="size-[18px]" aria-hidden />
        </button>
      </form>
      <p className="flex flex-wrap gap-2">
        {QUESTIONS.map((question) => (
          <Link
            key={question}
            href={`/voice?q=${encodeURIComponent(question)}`}
            className="rounded-full border px-3.5 py-1.5 text-sm text-muted-foreground hover:bg-secondary hover:text-foreground"
          >
            {question}
          </Link>
        ))}
      </p>
    </div>
  );
}

function Start() {
  const steps = [
    ["Choose a guide", "Follow the guides of a GitHub project, or upload a file."],
    ["Say what it is about", "Name the package, such as httpx or express, and the release the guide is right for."],
    ["Leave the rest to Phantom", "It reads every new release and tells you here when a sentence is no longer true."],
  ];
  return (
    <section className="px-2 sm:px-4">
      <ol className="grid gap-8 md:grid-cols-3">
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
    </section>
  );
}

function GuideList({ guides }: { guides: Guide[] }) {
  return (
    <section className="space-y-4">
      <h2 className={title}>Your guides</h2>
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {guides.map((g) => (
          <li key={g.id}>
            <Link
              href={`/documents/${g.id}`}
              className="flex h-full min-h-40 flex-col gap-4 pane p-6 transition-transform hover:-translate-y-0.5 hover:bg-muted motion-reduce:transform-none"
            >
              <span className="font-medium break-all">{g.name}</span>
              <span className="mt-auto space-y-3 text-sm">
                <Health problems={g.open_problems} checked={!!g.last_check} />
                <span className="block text-muted-foreground">
                  {g.open_problems > 0 && (
                    <span className="text-wrong">{many(g.open_problems, "problem")}, </span>
                  )}
                  {g.last_check
                    ? `checked against ${g.last_check.against}`
                    : g.watched_package
                      ? `watching ${plainName(g.watched_package)}, no new release yet`
                      : "never checked"}
                </span>
              </span>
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
    <div className="mx-auto max-w-6xl space-y-12 px-5 pt-5 pb-24 sm:px-8 sm:pt-8">
      <header className="stars relative overflow-hidden rounded-[32px] border text-foreground">
        <LivingOrb
          mood={data.working > 0 ? "thinking" : "calm"}
          className="mx-auto -mb-6 w-56 lg:absolute lg:top-1/2 lg:right-2 lg:mb-0 lg:w-[400px] lg:-translate-y-1/2"
        />
        <div className="relative z-[3] flex flex-col gap-8 px-6 pb-8 sm:px-10 sm:pb-10 lg:min-h-[420px] lg:max-w-[62%] lg:justify-between lg:pt-12">
          <div className="space-y-4">
            <h1 className="text-[34px] leading-[1.06] font-semibold tracking-[-0.035em] text-balance sm:text-5xl xl:text-[56px]">
              {headline(data)}
            </h1>
            <p className="max-w-md text-[17px] text-muted-foreground">
              {guides.length > 0
                ? status.join(" ")
                : "It tells you when a new release makes one of its sentences wrong, and writes the correction."}
            </p>
          </div>
          {guides.length > 0 ? (
            <AskBar />
          ) : (
            <p>
              <Link href="/documents" className={primary}>
                Choose a guide
              </Link>
            </p>
          )}
        </div>
      </header>

      {guides.length === 0 && <Start />}

      {problems.length > 0 && (
        <section aria-label="What needs you" className="space-y-4">
          <div className="grid items-start gap-4 grid-cols-[minmax(0,1fr)] lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
            <FirstProblem problem={problems[0]} />
            {problems.length > 1 && (
              <ul className={rows}>
                {problems.slice(1, SHOWN).map((p) => (
                  <ProblemRow key={p.id} problem={p} />
                ))}
              </ul>
            )}
          </div>
          {data.count > SHOWN && (
            <details>
              <summary className={`w-fit cursor-pointer ${link}`}>
                {data.count - SHOWN} more
              </summary>
              <ul className={`mt-4 ${rows}`}>
                {problems.slice(SHOWN).map((p) => (
                  <ProblemRow key={p.id} problem={p} />
                ))}
              </ul>
              {data.count > problems.length && (
                <p className="mt-4 text-sm text-muted-foreground">
                  The other {data.count - problems.length} are on the pages of your guides.
                </p>
              )}
            </details>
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
                {r.trouble && (
                  <p className="text-sm text-wrong">Do not merge it. {r.trouble}.</p>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {guides.length > 0 && <GuideList guides={guides} />}
    </div>
  );
}
