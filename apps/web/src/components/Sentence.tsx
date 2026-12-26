/** If a statement is a code example. The API writes these words (examples.py). */
export const isExample = (statement: string | null) =>
  /^This (code example|part of a code example) works as shown: /.test(statement ?? "");

export const codeText = "block font-mono text-[14px] leading-[1.75] break-words whitespace-pre-wrap sm:text-[15px]";

/** A code example, saved as one line, with each command on its own line again. */
export function Example({ children }: { children: string }) {
  return <span className={codeText}>{children.replace(/ (?=(>>>|\.\.\.) )/g, "\n")}</span>;
}

/** Text from a guide or a release note, with its `code` shown as code. In .rst guides it has
    two marks on each side. */
export default function Sentence({ children }: { children: string }) {
  return children.split(/(``[^\n]+?``|`[^`\n]+`)/).map((part, i) =>
    i % 2 ? (
      <code key={i} className="rounded-md bg-foreground/8 px-1 py-0.5 font-mono text-[0.88em] break-words">
        {part.replace(/^(`+)(.*)\1$/, "$2")}
      </code>
    ) : (
      part
    )
  );
}
