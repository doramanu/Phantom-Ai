import Sentence, { codeText } from "@/components/Sentence";

export type Word = { op: "same" | "removed" | "added"; text: string };

/** The marks around a code block are not shown. */
const withoutFence = (words: Word[]) =>
  words.map((w) => ({ ...w, text: w.text.replace(/(^|\n)\s*(`{3,}|~{3,})[\w+-]*[ \t]*(?=\n|$)\n?/g, "$1") }));

/** An edited passage with the removed and added words marked. */
export function Words({ words }: { words: Word[] }) {
  if (/^\s*(```|~~~|>>> )/.test(words[0]?.text ?? "")) {
    return (
      <span className={codeText}>
        <Marked words={withoutFence(words)} />
      </span>
    );
  }
  return <Marked words={words} />;
}

function Marked({ words }: { words: Word[] }) {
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
