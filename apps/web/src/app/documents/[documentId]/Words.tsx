import Sentence from "@/components/Sentence";

export type Word = { op: "same" | "removed" | "added"; text: string };

/** An edited passage with the removed and added words marked. */
export function Words({ words }: { words: Word[] }) {
  return words.map((w, i) => {
    if (w.op === "same") return <Sentence key={i}>{w.text}</Sentence>;
    // The space after a word is not part of the correction.
    const text = w.text.trimEnd();
    const space = w.text.slice(text.length);
    return (
      <span key={i}>
        {w.op === "added" ? (
          <ins className="rounded-md bg-fix-soft box-decoration-clone px-1 py-0.5 text-fix no-underline [&_code]:bg-transparent [&_code]:px-0">
            <Sentence>{text}</Sentence>
          </ins>
        ) : (
          <del className="text-muted-foreground decoration-[1.5px] [&_code]:bg-transparent [&_code]:px-0">
            <Sentence>{text}</Sentence>
          </del>
        )}
        {space}
      </span>
    );
  });
}
