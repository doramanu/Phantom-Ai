/** Text from a guide or a release note, with its `code` shown as code. */
export default function Sentence({ children }: { children: string }) {
  return children.split(/(`[^`\n]+`)/).map((part, i) =>
    i % 2 ? (
      <code key={i} className="rounded-md bg-foreground/8 px-1 py-0.5 font-mono text-[0.88em] break-words">
        {part.slice(1, -1)}
      </code>
    ) : (
      part
    )
  );
}
