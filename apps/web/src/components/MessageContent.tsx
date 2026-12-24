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
        <code className="bg-gray-200 rounded px-1 py-0.5 text-sm font-mono">
          {children}
        </code>
      );
    }

    return (
      <SyntaxHighlighter
        style={oneDark}
        language={match[1]}
        PreTag="div"
        customStyle={{ borderRadius: "0.5rem", fontSize: "0.875rem" }}
      >
        {String(children).replace(/\n$/, "")}
      </SyntaxHighlighter>
    );
  },
  p({ children }) {
    return <p className="mb-2 last:mb-0">{children}</p>;
  },
  ul({ children }) {
    return <ul className="list-disc pl-5 mb-2">{children}</ul>;
  },
  ol({ children }) {
    return <ol className="list-decimal pl-5 mb-2">{children}</ol>;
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
        className="underline text-blue-600"
      >
        {children}
      </a>
    );
  },
};

export default function MessageContent({ content }: { content: string }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
      {content}
    </ReactMarkdown>
  );
}
