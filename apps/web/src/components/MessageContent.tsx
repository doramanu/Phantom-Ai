"use client";

import React from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Prism as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";

export default function MessageContent({ content }: { content: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm]}
      components={{
        code(props: any) {
          const { className, children } = props;
          const match = /language-(\w+)/.exec(className || "");
          const isInline = !match;

          if (isInline) {
            return (
              <code className="bg-gray-200 rounded px-1 py-0.5 text-sm font-mono">
                {children}
              </code>
            );
          }

          return (
            <SyntaxHighlighter
              style={oneDark}
              language={match ? match[1] : "text"}
              PreTag="div"
              customStyle={{ borderRadius: "0.5rem", fontSize: "0.875rem" }}
            >
              {String(children).replace(/\n$/, "")}
            </SyntaxHighlighter>
          );
        },
        p(props: any) {
          return <p className="mb-2 last:mb-0">{props.children}</p>;
        },
        ul(props: any) {
          return <ul className="list-disc pl-5 mb-2">{props.children}</ul>;
        },
        ol(props: any) {
          return <ol className="list-decimal pl-5 mb-2">{props.children}</ol>;
        },
        a(props: any) {
          return React.createElement(
            "a",
            {
              href: props.href,
              target: "_blank",
              rel: "noopener noreferrer",
              className: "underline text-blue-600",
            },
            props.children
          );
        },
      }}
    >
      {content}
    </ReactMarkdown>
  );
}
