"use client";

import { cn } from "@/lib/utils";

/* Phantom's mark: a guide is a line, and it breaks where the guide stopped being true. */

/** A whole line for a guide that is right, a broken one for a guide that is not. */
export function Health({ problems, checked }: { problems: number; checked: boolean }) {
  if (problems > 0) {
    return (
      <span aria-hidden className="flex items-center">
        <span className="h-0.5 flex-[3] bg-foreground" />
        <span className="h-3 w-0.5 -skew-x-12 bg-foreground" />
        <span className="w-1.5" />
        <span className="h-3 w-0.5 -skew-x-12 bg-wrong" />
        <span className="flex-[2] border-t-2 border-dashed border-wrong" />
      </span>
    );
  }
  return (
    <span
      aria-hidden
      className={cn(
        "my-[5px] block border-t-2",
        checked ? "border-foreground" : "border-dotted border-input"
      )}
    />
  );
}

/** From one release to another. */
export function Releases({ from, to }: { from: string; to: string }) {
  return (
    <span className="inline-flex max-w-full items-center gap-2.5 font-mono text-sm">
      <span className="break-all">{from}</span>
      <span aria-hidden className="flex w-10 shrink-0 items-center">
        <span className="size-1.5 rounded-full bg-muted-foreground" />
        <span className="h-px flex-1 bg-muted-foreground" />
        <span className="size-1.5 rounded-full bg-foreground" />
      </span>
      <span className="sr-only">to</span>
      <span className="break-all">{to}</span>
    </span>
  );
}

export type Mark = { id: string; verdict: "wrong" | "unsure" | "true"; label: string };

/** The whole guide at a glance: a line with one part for each statement, broken where one is
 *  wrong. The marks lead to the statements, or call `choose`. */
export function GuideLine({
  marks,
  chosen,
  choose,
}: {
  marks: Mark[];
  chosen?: string;
  choose?: (id: string) => void;
}) {
  return (
    <div className="flex h-10 items-center">
      {marks.map((m) =>
        m.verdict === "true" ? (
          <span key={m.id} aria-hidden className="h-0.5 min-w-px flex-1 bg-muted-foreground/60" />
        ) : (
          <a
            key={m.id}
            href={`#s-${m.id}`}
            onClick={(e) => {
              if (!choose) return;
              e.preventDefault();
              choose(m.id);
            }}
            aria-current={m.id === chosen || undefined}
            title={m.label}
            aria-label={`${m.verdict === "wrong" ? "Wrong" : "Needs a look"}: ${m.label}`}
            className="group flex h-full min-w-2.5 flex-1 items-center justify-center rounded-md"
          >
            <span
              className={cn(
                "w-1 -skew-x-12 rounded-[1px] transition-[height] group-hover:h-10",
                m.verdict === "wrong" ? "h-8 bg-wrong" : "h-5 bg-unsure",
                m.id === chosen && "h-10 w-1.5 shadow-[0_0_18px_2px_currentColor]",
                m.verdict === "wrong" ? "text-wrong/60" : "text-unsure/60"
              )}
            />
          </a>
        )
      )}
    </div>
  );
}
