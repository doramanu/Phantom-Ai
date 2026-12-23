export type Word = { op: "same" | "removed" | "added"; text: string };

/** An edited passage with the removed and added words marked. */
export function Words({ words }: { words: Word[] }) {
  return words.map((w, i) =>
    w.op === "same" ? (
      <span key={i}>{w.text}</span>
    ) : w.op === "added" ? (
      <ins key={i} className="bg-green-100 no-underline">
        {w.text}
      </ins>
    ) : (
      <del key={i} className="bg-red-100">
        {w.text}
      </del>
    )
  );
}
