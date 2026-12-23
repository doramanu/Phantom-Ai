import Link from "next/link";
import Orb from "@/components/Orb";
import ReleaseLine from "@/components/ReleaseLine";
import { Words } from "@/app/documents/[documentId]/Words";

const STEPS = [
  ["Reads your guide", "It lists every claim the guide makes, each with a quote from the text."],
  ["Follows the software", "It watches a Python or JavaScript package and reads the notes of each new release."],
  ["Checks its suspicions", "It runs the old and the new version to see since when a sentence is wrong."],
  ["Writes the correction", "After you approve, it opens a draft pull request on GitHub. It never publishes by itself."],
];

/** For visitors: one real example says more than a list of features. */
export default function Landing() {
  return (
    <main className="overflow-x-clip">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 sm:px-8">
        <span className="flex items-center gap-2.5 text-[17px] font-semibold tracking-tight">
          <Orb className="size-5" /> Phantom
        </span>
        <Link href="/login" className="rounded-full px-4 py-2 text-sm font-medium hover:bg-secondary">
          Sign in
        </Link>
      </header>

      <section className="mx-auto max-w-4xl px-5 pt-16 text-center sm:pt-24">
        <h1 className="text-[44px] leading-[1.02] font-semibold tracking-[-0.045em] text-balance sm:text-7xl">
          Your guide was right. Then the software changed.
        </h1>
        <p className="mx-auto mt-6 max-w-xl text-lg leading-relaxed text-balance text-muted-foreground sm:text-xl">
          Phantom reads every new release, finds the sentences it made wrong, and writes the
          correction. You decide what gets published.
        </p>
        <Link
          href="/register"
          className="mt-9 inline-block rounded-full bg-primary px-7 py-3.5 font-medium text-primary-foreground hover:opacity-85"
        >
          Create an account
        </Link>
      </section>

      <div className="relative mx-auto mt-16 max-w-3xl px-5 sm:mt-20">
        <div aria-hidden className="glow absolute inset-x-0 -inset-y-10" />
        <figure className="correcting relative space-y-8 rounded-[28px] border bg-card p-7 shadow-[0_30px_80px_-30px_rgb(20_24_60/0.35)] sm:p-12">
          <figcaption className="text-sm text-muted-foreground">
            Example: a guide about the Python package httpx
          </figcaption>
          <blockquote className="text-2xl leading-relaxed font-medium tracking-[-0.02em] sm:text-[32px] sm:leading-[1.45]">
            <Words
              words={[
                { op: "same", text: "The client " },
                { op: "removed", text: "follows redirects by default." },
                { op: "same", text: " " },
                { op: "added", text: "only follows redirects if you set follow_redirects=True." },
              ]}
            />
          </blockquote>
          <ReleaseLine
            test={{ outcome: "changed", last_true: "0.19.0", first_wrong: "0.20.0" }}
          />
        </figure>
      </div>

      <section className="mx-auto max-w-5xl px-5 py-28 sm:px-8 sm:py-36">
        <h2 className="max-w-2xl text-3xl leading-tight font-semibold tracking-[-0.03em] text-balance sm:text-[40px]">
          For people who write guides about software.
        </h2>
        <p className="mt-4 max-w-xl text-lg text-muted-foreground">
          Maintainers, teachers, and teams with their own handbooks.
        </p>
        <ol className="mt-14 grid gap-x-16 gap-y-10 sm:grid-cols-2">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="border-t pt-5">
              <span className="text-sm text-muted-foreground">{i + 1}</span>
              <h3 className="mt-2 text-lg font-semibold tracking-tight">{title}</h3>
              <p className="mt-1 leading-relaxed text-muted-foreground">{text}</p>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
