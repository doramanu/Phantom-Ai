import Link from "next/link";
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
    <main className="mx-auto flex min-h-dvh max-w-5xl flex-col px-5 py-6 sm:px-8">
      <header className="flex items-center justify-between">
        <span className="text-lg font-semibold tracking-tight">Phantom</span>
        <Link href="/login" className="rounded-md px-3 py-2 text-sm font-medium hover:bg-secondary">
          Sign in
        </Link>
      </header>
      <div className="grid flex-1 items-center gap-12 py-16 md:py-24 md:grid-cols-[1.1fr_1fr]">
        <div className="space-y-6">
          <h1 className="text-4xl font-semibold tracking-tight text-balance sm:text-5xl">
            Your guide was right. Then the software changed.
          </h1>
          <p className="max-w-md text-lg text-muted-foreground">
            Phantom reads every new release, finds the sentences it made wrong, and writes
            the correction. You decide what gets published.
          </p>
          <Link
            href="/register"
            className="inline-block rounded-md bg-primary px-5 py-2.5 font-medium text-primary-foreground hover:opacity-90"
          >
            Create an account
          </Link>
        </div>
        <figure className="space-y-5 rounded-lg border bg-card p-6">
          <figcaption className="text-sm text-muted-foreground">
            Example: a guide about the Python package httpx
          </figcaption>
          <blockquote className="font-quote text-2xl leading-relaxed">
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
      <section className="space-y-8 border-t py-12">
        <div className="max-w-2xl space-y-3">
          <h2 className="text-2xl font-semibold tracking-tight">What Phantom does</h2>
          <p className="text-muted-foreground">
            It is for people who write guides about software: maintainers, teachers and
            teams with their own handbooks.
          </p>
        </div>
        <ol className="grid gap-x-12 gap-y-6 sm:grid-cols-2">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="flex gap-4">
              <span className="font-mono text-muted-foreground">{i + 1}</span>
              <div>
                <h3 className="font-medium">{title}</h3>
                <p className="text-muted-foreground">{text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>
    </main>
  );
}
