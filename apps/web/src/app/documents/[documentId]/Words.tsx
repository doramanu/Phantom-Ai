export type Word = { op: "same" | "removed" | "added"; text: string };

/** An edited passage with the removed and added words marked. */
export function Words({ words }: { words: Word[] }) {
  return words.map((w, i) =>
    w.op === "same" ? (
      <span key={i}>{w.text}</span>
    ) : w.op === "added" ? (
      <ins key={i} className="rounded-sm bg-fix-soft box-decoration-clone px-0.5 text-fix no-underline">
        {w.text}
      </ins>
    ) : (
      <del key={i} className="text-muted-foreground decoration-[1.5px]">
        {w.text}
      </del>
    )
  );
}
