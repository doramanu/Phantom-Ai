"use client";

import { ArrowLeft, ArrowRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { TestOutcome, type ReleaseTest } from "@/app/documents/[documentId]/ReleaseTests";
import { Words, type Word } from "@/app/documents/[documentId]/Words";
import { GuideLine } from "@/components/GuideLine";
import { button, Fold, subtitle } from "@/components/kit";
import LivingOrb from "@/components/LivingOrb";
import Orb from "@/components/Orb";
import Sentence, { Example, isExample } from "@/components/Sentence";
import { cn } from "@/lib/utils";
import recorded from "./example.json";
import { LICENCE } from "./licence";

type Fix = {
  old: string;
  new?: string;
  words?: Word[];
  warning?: string | null;
  refused?: string;
  confirmed?: boolean;
};
type Statement = {
  id: string;
  content: string;
  cited: string;
  verdict: "wrong" | "unsure" | "true";
  quote?: string | null;
  reason?: string | null;
  test?: Omit<ReleaseTest, "statement_id">;
  fix?: Fix;
  review?: { theirs: string; comment: string };
};
const example = recorded as unknown as {
  source: string;
  package: string;
  old: string;
  new: string;
  last: string;
  model: string;
  statements: Statement[];
};
const { statements } = example;
const proved = (s: Statement) => s.test?.outcome === "changed";
const asked = statements.filter((s) => s.verdict !== "true");
/** The best supported ones come first. */
const support = (s: Statement) => Number(proved(s)) + Number(s.fix?.confirmed ?? false);
const alarms = [...asked].sort((a, b) => support(b) - support(a));
const facts = [
  [statements.length, "statements read"],
  [alarms.length, "questioned"],
  [alarms.filter(proved).length, "confirmed by a test"],
  [alarms.filter((s) => s.fix?.confirmed).length, "corrections confirmed by a test"],
] as const;
const link = "underline decoration-input underline-offset-4 hover:text-foreground";

function Step({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <li className="grid gap-x-10 gap-y-2 py-6 md:grid-cols-[11rem_minmax(0,1fr)]">
      <h3 className="text-sm text-muted-foreground md:pt-1">{title}</h3>
      <div className="min-w-0 break-words">{children}</div>
    </li>
  );
}

function Correction({ fix }: { fix?: Fix }) {
  if (!fix?.new) {
    return (
      <p className="text-muted-foreground">
        None. {fix?.refused ? `${fix.refused}.` : ""} Phantom leaves this one to a person.
      </p>
    );
  }
  return (
    <div className="space-y-3">
      <blockquote className="text-lg leading-relaxed font-medium tracking-[-0.01em] whitespace-pre-line">
        {fix.words ? <Words words={fix.words} /> : <Sentence>{fix.new}</Sentence>}
      </blockquote>
      <p className={cn("text-sm", fix.warning ? "text-unsure" : "text-muted-foreground")}>
        {fix.warning
          ? `${fix.warning}.`
          : fix.confirmed
            ? `A second test confirmed it: the new text is right in ${example.new}.`
            : "No test has confirmed the new text, so a person should read it with care."}
      </p>
    </div>
  );
}

function Finding({ s }: { s: Statement }) {
  return (
    <ol className="divide-y">
      <Step title="The guide says">
        <blockquote className="text-lg leading-relaxed font-medium tracking-[-0.01em] whitespace-pre-line sm:text-xl">
          {isExample(s.content) ? <Example>{s.cited}</Example> : <Sentence>{s.cited}</Sentence>}
        </blockquote>
      </Step>
      <Step title={`What changed in ${example.new}`}>
        {s.quote && (
          <p className="leading-relaxed">
            &ldquo;<Sentence>{s.quote}</Sentence>&rdquo;
          </p>
        )}
        {s.reason && (
          <p className={cn(s.quote ? "mt-1 text-sm text-muted-foreground" : "leading-relaxed")}>
            {s.quote && "Phantom: "}
            <Sentence>{s.reason}</Sentence>
          </p>
        )}
        {!s.quote && (
          <p className="mt-1 text-sm text-muted-foreground">
            The model gave this reason but no complete answer, so Phantom only counted it as unsure.
          </p>
        )}
      </Step>
      <Step title="So it ran the software">
        {s.test && <TestOutcome test={{ ...s.test, statement_id: s.id } as ReleaseTest} />}
      </Step>
      <Step title="Its correction">
        <Correction fix={s.fix} />
      </Step>
      {s.review && (
        <Step title="What HTTPX wrote itself">
          <blockquote className="leading-relaxed">
            {isExample(s.content) ? (
              <Example>{s.review.theirs}</Example>
            ) : (
              <Sentence>{s.review.theirs.replaceAll("**", "")}</Sentence>
            )}
          </blockquote>
          <p className="mt-1 text-sm text-muted-foreground">{s.review.comment}</p>
        </Step>
      )}
    </ol>
  );
}

/** One real result to click through, for people without an account. On the demo site nobody can
 * make one, so there the buttons lead to the `code`. */
export default function Demo({ code }: { code?: string }) {
  const [at, setAt] = useState(0);
  const s = alarms[at];
  return (
    <main className="stars min-h-dvh overflow-x-clip">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-5 py-5 sm:px-8">
        <Link href="/" className="flex items-center gap-2.5 text-[17px] font-semibold tracking-tight">
          <Orb className="size-5" /> Phantom
        </Link>
        <Link href={code ?? "/register"} className={button.soft}>
          {code ? "See the code" : "Create an account"}
        </Link>
      </header>

      <div className="mx-auto max-w-6xl space-y-16 px-5 pt-6 pb-24 sm:px-8 sm:pt-12">
        <section className="flex items-center justify-between gap-8">
          <div className="max-w-3xl space-y-5">
            <h1 className="text-[38px] leading-[1.04] font-semibold tracking-[-0.04em] text-balance sm:text-6xl">
              One release broke this guide. See what Phantom found.
            </h1>
            <p className="max-w-2xl text-lg leading-relaxed text-muted-foreground">
              This is a real result. The guide is the quickstart of{" "}
              <a
                href={example.source}
                target="_blank"
                rel="noopener noreferrer"
                className={link}
              >
                HTTPX {example.old}
              </a>
              , a popular Python library. In October 2021, version {example.new} came out. Phantom
              got the old guide and the release note. It never saw how HTTPX fixed the guide.
            </p>
          </div>
          <LivingOrb className="-my-10 w-72 shrink-0 max-lg:hidden" />
        </section>

        <dl className="grid grid-cols-2 gap-x-6 gap-y-8 sm:grid-cols-4">
          {facts.map(([value, label]) => (
            <div key={label} className="flex flex-col-reverse">
              <dt className="text-sm text-muted-foreground">{label}</dt>
              <dd className="text-4xl font-semibold tracking-[-0.03em]">{value}</dd>
            </div>
          ))}
        </dl>

        <section aria-label="What Phantom found" className="space-y-5">
          <div className="space-y-1">
            <h2 className={subtitle}>The guide, from its first statement to its last</h2>
            <p className="text-sm text-muted-foreground">
              Red: a test showed that the software changed there. Amber: no test could confirm it.
              Click one to see why.
            </p>
          </div>
          <GuideLine
            marks={statements.map((x) => ({
              id: x.id,
              verdict: x.verdict === "true" ? "true" : proved(x) ? "wrong" : "unsure",
              label: x.content,
            }))}
            chosen={s.id}
            choose={(id) => setAt(alarms.findIndex((x) => x.id === id))}
          />
          <article aria-live="polite" className="pane px-6 pt-5 pb-2 sm:px-9">
            <div className="flex items-center justify-between gap-4 border-b pb-5">
              <p>
                <span className={cn("font-medium", proved(s) ? "text-wrong" : "text-unsure")}>
                  {proved(s) ? `Changed in ${example.new}` : "Not confirmed"}
                </span>
                <span className="ml-3 text-sm text-muted-foreground tabular-nums">
                  {at + 1} of {alarms.length}
                </span>
              </p>
              <div className="flex gap-2">
                <button
                  onClick={() => setAt((n) => (n + alarms.length - 1) % alarms.length)}
                  aria-label="The one before"
                  className={cn(button.soft, "w-10 px-0")}
                >
                  <ArrowLeft className="size-4" aria-hidden />
                </button>
                <button onClick={() => setAt((n) => (n + 1) % alarms.length)} className={button.main}>
                  Next <ArrowRight className="size-4" aria-hidden />
                </button>
              </div>
            </div>
            <Finding key={s.id} s={s} />
          </article>
        </section>

        <section className="grid gap-x-16 gap-y-10 md:grid-cols-2">
          <div className="space-y-3">
            <h2 className={subtitle}>How this was made</h2>
            <p className="leading-relaxed text-muted-foreground">
              The guide went through the same steps as in the app, and the answers are shown as they
              came. The model was {example.model}. The tests ran on real releases of HTTPX, up to{" "}
              {example.last}. In the first recording, Phantom missed all three broken code examples.
              So it was taught to read code and to look for an old name in the whole guide.
            </p>
          </div>
          <div className="space-y-3">
            <h2 className={subtitle}>What it missed</h2>
            <p className="leading-relaxed text-muted-foreground">
              HTTPX also made a sentence about errors more exact and removed one about text encoding.
              Phantom noticed neither. And the AI doubted two of its own corrections that were
              right. They are shown because a test ran them on the real release.
            </p>
          </div>
          <div className="space-y-3">
            <h2 className={subtitle}>An example is not proof</h2>
            <p className="leading-relaxed text-muted-foreground">
              This release was used while Phantom was built, and the model may have known it. So
              Phantom was measured on 24 other releases: it found 14 of 17 wrong statements, and 14 of
              its 15 alarms were right. In a second study on 80 more releases it found 37 of 71, fewer
              than simply watching the changed text (43), but 37 of its 49 alarms were right.
            </p>
          </div>
          <div className="space-y-3">
            <h2 className={subtitle}>Whose words these are</h2>
            <p className="leading-relaxed text-muted-foreground">
              The guide and the release note belong to HTTPX, © 2019 Encode OSS Ltd, and are quoted
              under the BSD-3-Clause licence. HTTPX fixed its own guide long ago and has nothing to
              do with Phantom.
            </p>
            <Fold title="Read the licence">
              <p className="text-sm leading-relaxed whitespace-pre-line text-muted-foreground">
                {LICENCE}
              </p>
            </Fold>
          </div>
        </section>

        <section className="flex flex-wrap items-center justify-between gap-6 border-t pt-10">
          <p className="text-2xl font-semibold tracking-tight text-balance">
            Your guides have a line like this too.
          </p>
          <Link href={code ?? "/register"} className={button.main}>
            {code ? "Run it with your own" : "Give Phantom a guide"}
          </Link>
        </section>
      </div>
    </main>
  );
}
