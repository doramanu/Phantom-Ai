"use client";

import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";

const components: Components = {
  code({ className, children }) {
    const match = /language-(\w+)/.exec(className || "");

    if (!match) {
      return (
        <code className="rounded-md border bg-card px-1.5 py-0.5 font-mono text-[0.88em]">
          {children}
        </code>
      );
    }

    return (
      <SyntaxHighlighter
        style={oneDark}
        language={match[1]}
        PreTag="div"
        customStyle={{
          margin: "0.85em 0 0",
          border: "1px solid var(--border)",
          borderRadius: "1rem",
          background: "var(--card)",
          padding: "1rem 1.25rem",
          fontSize: "0.85rem",
        }}
        codeTagProps={{ style: { background: "none", fontFamily: "var(--font-geist-mono)" } }}
      >
        {String(children).replace(/\n$/, "")}
      </SyntaxHighlighter>
    );
  },
  // Never load a picture: its address could carry private text to another website.
  img({ alt }) {
    return <span className="italic">[Picture{alt ? `: ${alt}` : ""}]</span>;
  },
  a({ href, children }) {
    return (
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="text-fix underline decoration-fix/40 underline-offset-4 hover:decoration-current"
      >
        {children}
      </a>
    );
  },
};

export default function MessageContent({ content }: { content: string }) {
  return (
    <div className="answer">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {content}
      </ReactMarkdown>
    </div>
  );
}
