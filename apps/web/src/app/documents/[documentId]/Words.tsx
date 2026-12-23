export type Word = { op: "same" | "removed" | "added"; text: string };

/** An edited passage with the removed and added words marked. */
export function Words({ words }: { words: Word[] }) {
  return words.map((w, i) =>
    w.op === "same" ? (
      <span key={i}>{w.text}</span>
    ) : w.op === "added" ? (
      <ins key={i} className="rounded-xs bg-ok-soft text-ok no-underline">
        {w.text}
      </ins>
    ) : (
      <del key={i} className="text-wrong decoration-wrong decoration-2">
        {w.text}
      </del>
    )
  );
}
