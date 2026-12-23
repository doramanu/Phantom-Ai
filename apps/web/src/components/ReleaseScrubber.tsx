"use client";

import { useEffect, useRef, useState } from "react";
import { Words } from "@/app/documents/[documentId]/Words";
import { cn } from "@/lib/utils";

// What really happens: httpx stopped following redirects by default in 0.20.0.
const RELEASES = ["0.17.0", "0.18.0", "0.19.0", "0.20.0", "0.21.0", "0.22.0"];
const BREAK = 3;

/** A guide's sentence and the software it talks about, at a release the visitor picks. */
export default function ReleaseScrubber() {
  const [at, setAt] = useState(0);
  const [fixed, setFixed] = useState(false);
  const touched = useRef(false);
  const box = useRef<HTMLDivElement>(null);
  const wrong = at >= BREAK;

  // It plays by itself once, up to the release that broke the sentence.
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let timer: ReturnType<typeof setInterval>;
    const seen = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        seen.disconnect();
        timer = setInterval(() => {
          if (touched.current) clearInterval(timer);
          else setAt((n) => Math.min(n + 1, BREAK));
        }, 1100);
      },
      { threshold: 0.6 }
    );
    seen.observe(box.current!);
    return () => {
      seen.disconnect();
      clearInterval(timer);
    };
  }, []);

  const place = (i: number) => `${(i / (RELEASES.length - 1)) * 100}%`;
  return (
    <div ref={box} className="space-y-10">
      <div className="grid gap-4 md:grid-cols-[1.25fr_1fr]">
        <div
          className={cn(
            "flex min-h-72 flex-col rounded-[28px] border bg-card p-7 transition-colors duration-500 sm:p-9",
            wrong && !fixed && "border-wrong/60"
          )}
        >
          <p className="text-sm text-muted-foreground">Your guide</p>
          <p className="mt-5 text-2xl leading-snug font-medium tracking-[-0.02em] sm:text-3xl sm:leading-[1.4]">
            {fixed ? (
              <Words
                words={[
                  { op: "same", text: "HTTPX " },
                  { op: "removed", text: "follows redirects by default." },
                  { op: "same", text: " " },
                  { op: "added", text: "only follows redirects if you set follow_redirects=True." },
                ]}
              />
            ) : (
              <span
                className={cn(
                  "decoration-wrong decoration-wavy decoration-2 underline-offset-8 transition-colors duration-500",
                  wrong && "text-wrong underline"
                )}
              >
                HTTPX follows redirects by default.
              </span>
            )}
          </p>
          <div className="mt-auto flex min-h-11 flex-wrap items-center justify-between gap-3 pt-6">
            <span
              aria-live="polite"
              className={cn("text-sm", wrong && !fixed ? "text-wrong" : "text-muted-foreground")}
            >
              {fixed
                ? "Corrected. You decide if it gets published."
                : wrong
                  ? "Wrong since 0.20.0, and nobody told you."
                  : `True in ${RELEASES[at]}.`}
            </span>
            {(wrong || fixed) && (
              <button
                onClick={() => {
                  touched.current = true;
                  setFixed(!fixed);
                }}
                className="rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground hover:opacity-85"
              >
                {fixed ? "Start over" : "Let Phantom fix it"}
              </button>
            )}
          </div>
        </div>
        <div className="flex min-h-52 flex-col rounded-[28px] border bg-background p-7 sm:p-9">
          <p className="text-sm text-muted-foreground">
            What httpx <span className="font-mono">{RELEASES[at]}</span> really does
          </p>
          <pre className="mt-5 font-mono text-[13px] leading-7 whitespace-pre-wrap">
            <span className="text-muted-foreground">&gt;&gt;&gt; </span>
            {'httpx.get("http://github.com")\n'}
            <span className={wrong ? "text-wrong" : "text-fix"}>
              {wrong ? "<Response [301 Moved Permanently]>" : "<Response [200 OK]>"}
            </span>
          </pre>
          <p className="mt-auto pt-6 text-sm text-muted-foreground">
            {wrong
              ? "It stops at the redirect. The guide says it wouldn't."
              : "It follows the redirect, as the guide says."}
          </p>
        </div>
      </div>

      <div className="px-3">
        <div className="relative h-11">
          <input
            type="range"
            min={0}
            max={RELEASES.length - 1}
            value={at}
            onChange={(e) => {
              touched.current = true;
              setAt(Number(e.target.value));
              setFixed(false);
            }}
            aria-label="Release of httpx"
            aria-valuetext={RELEASES[at]}
            className="peer absolute -inset-x-3 inset-y-0 z-10 w-[calc(100%+1.5rem)] cursor-grab opacity-0 active:cursor-grabbing"
          />
          <div className="absolute top-1/2 right-[calc(40%+6px)] left-0 h-0.5 -translate-y-1/2 bg-foreground/70" />
          <div className="absolute top-1/2 right-0 left-[60%] -translate-y-1/2 border-t-2 border-dashed border-wrong" />
          {RELEASES.map((release, i) => (
            <span
              key={release}
              style={{ left: place(i) }}
              className={cn(
                "absolute top-1/2 size-2 -translate-1/2 rounded-full",
                i >= BREAK ? "bg-wrong" : "bg-foreground"
              )}
            />
          ))}
          <span
            style={{ left: place(at) }}
            className="orb absolute top-1/2 size-9 -translate-1/2 shadow-[0_0_28px_4px_rgb(111_140_255/0.55)] transition-[left] duration-300 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-4 peer-focus-visible:outline-ring"
          />
        </div>
        <div aria-hidden className="relative mt-1 h-6">
          {RELEASES.map((release, i) => (
            <span
              key={release}
              style={{ left: place(i) }}
              className={cn(
                "absolute -translate-x-1/2 font-mono text-[13px]",
                i === at ? (wrong ? "text-wrong" : "text-foreground") : "text-muted-foreground"
              )}
            >
              {release}
            </span>
          ))}
        </div>
        <p className="mt-6 text-center text-sm text-muted-foreground">
          Drag the ball through the releases of httpx.
        </p>
      </div>
    </div>
  );
}
