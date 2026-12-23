import { cn } from "@/lib/utils";

export type ReleaseTest = {
  outcome: "changed" | "still_true" | "inconclusive" | "untestable" | null;
  last_true: string | null;
  first_wrong: string | null;
};

/** Where a sentence stopped being true: a line that breaks between two releases. */
export default function ReleaseLine({ test }: { test: ReleaseTest | null }) {
  if (test?.outcome !== "changed") {
    return (
      <p className="text-sm text-muted-foreground">
        {test?.outcome === "still_true"
          ? "Maybe a false alarm: in a test, the newer release still behaved the old way."
          : "No test has confirmed this yet."}
      </p>
    );
  }
  const end = "flex flex-col gap-0.5 whitespace-nowrap";
  const release = "font-mono text-sm";
  return (
    <div className="flex max-w-md items-end gap-3">
      <p className={end}>
        <span className="text-xs text-muted-foreground">Right in</span>
        <span className={release}>{test.last_true}</span>
      </p>
      <div aria-hidden className="mb-2 flex min-w-16 flex-1 items-center">
        <span className="size-2 rounded-full bg-foreground" />
        <span className="h-0.5 flex-1 bg-foreground" />
        <span className="h-3 w-0.5 -skew-x-12 bg-foreground" />
        <span className="w-1.5" />
        <span className="h-3 w-0.5 -skew-x-12 bg-wrong" />
        <span className="flex-1 border-t-2 border-dashed border-wrong" />
        <span className="size-2 rounded-full bg-wrong" />
      </div>
      <p className={cn(end, "text-wrong")}>
        <span className="text-xs">Wrong since</span>
        <span className={cn(release, "font-medium")}>{test.first_wrong}</span>
      </p>
    </div>
  );
}
