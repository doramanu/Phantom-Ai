import Link from "next/link";
import LivingOrb from "@/components/LivingOrb";
import Orb from "@/components/Orb";
import ReleaseScrubber from "@/components/ReleaseScrubber";

const STEPS = [
  ["Reads your guide", "It lists every claim the guide makes, each with a quote from the text."],
  ["Follows the software", "It watches a Python or JavaScript package and reads the notes of each new release."],
  ["Checks its suspicions", "It runs the old and the new version to see since when a sentence is wrong."],
  ["Writes the correction", "After you approve, it opens a draft pull request on GitHub. It never publishes by itself."],
];
const RELEASES = ["httpx 0.20.0", "express 5.0.0", "react 19.0.0", "pydantic 2.0", "vite 6.0.0"];
const button =
  "inline-block rounded-full bg-primary px-7 py-3.5 font-medium text-primary-foreground hover:opacity-85";

/** For visitors: Phantom itself, then its work to play with. */
export default function Landing() {
  return (
    <main className="stars min-h-dvh overflow-x-clip text-foreground">
      <header className="mx-auto flex max-w-7xl items-center justify-between px-5 py-5 sm:px-8">
        <span className="flex items-center gap-2.5 text-[17px] font-semibold tracking-tight">
          <Orb className="size-5" /> Phantom
        </span>
        <Link href="/login" className="rounded-full px-4 py-2 text-sm font-medium hover:bg-secondary">
          Sign in
        </Link>
      </header>

      <section className="mx-auto grid max-w-7xl items-center gap-4 px-5 pb-20 sm:px-8 lg:min-h-[calc(100dvh-80px)] lg:grid-cols-[1fr_1.05fr] lg:pb-28">
        <LivingOrb
          releases={RELEASES}
          className="mx-auto w-full max-w-[min(88vw,46dvh)] lg:order-2 lg:max-w-[min(100%,74dvh)]"
        />
        <div className="space-y-7 text-center lg:text-left">
          <h1 className="text-[44px] leading-none font-semibold tracking-[-0.045em] sm:text-6xl xl:text-[80px]">
            <span className="block text-balance">Your guide was right.</span>{" "}
            <span className="block text-balance text-muted-foreground">
              Then the software changed.
            </span>
          </h1>
          <p className="mx-auto max-w-lg text-lg leading-relaxed text-muted-foreground lg:mx-0 xl:text-xl">
            Phantom reads every new release, finds the sentences it made wrong, and writes
            the correction. You decide what gets published.
          </p>
          <p className="flex flex-wrap items-center justify-center gap-3 lg:justify-start">
            <Link href="/demo" className={button}>
              See a real example
            </Link>
            <Link
              href="/register"
              className="rounded-full px-5 py-3.5 font-medium hover:bg-secondary"
            >
              Create an account
            </Link>
          </p>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-28">
        <h2 className="mx-auto mb-14 max-w-3xl text-center text-4xl leading-[1.05] font-semibold tracking-[-0.04em] text-balance sm:text-6xl">
          Watch a true sentence turn wrong.
        </h2>
        <ReleaseScrubber />
      </section>

      <section className="mx-auto max-w-6xl px-5 py-20 sm:px-8 sm:py-28">
        <h2 className="max-w-2xl text-4xl leading-[1.05] font-semibold tracking-[-0.04em] text-balance sm:text-5xl">
          For people who write guides about software.
        </h2>
        <ol className="mt-14 grid gap-x-16 gap-y-12 sm:grid-cols-2">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="flex gap-6">
              <span className="text-5xl leading-none font-semibold tracking-tighter text-muted-foreground/50">
                {i + 1}
              </span>
              <div>
                <h3 className="text-xl font-semibold tracking-tight">{title}</h3>
                <p className="mt-1.5 leading-relaxed text-muted-foreground">{text}</p>
              </div>
            </li>
          ))}
        </ol>
        <p className="mt-20 text-center">
          <Link href="/register" className={button}>
            Give Phantom your first guide
          </Link>
        </p>
      </section>
    </main>
  );
}
