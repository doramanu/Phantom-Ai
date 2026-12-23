import { cn } from "@/lib/utils";

/** Phantom itself. */
export default function Orb({ className }: { className?: string }) {
  return <span aria-hidden className={cn("orb inline-block shrink-0", className)} />;
}
