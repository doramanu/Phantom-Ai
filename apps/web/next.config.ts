import type { NextConfig } from "next";

// The demo as plain files, for a host without a server: pnpm build:demo. Then only the files
// named page.demo.tsx and layout.demo.tsx count as pages, so nothing of the app is in it.
const demoSite: NextConfig = {
  output: "export",
  pageExtensions: ["demo.tsx"],
  basePath: process.env.DEMO_PATH ?? "",
  agentRules: false,
  experimental: { agentUpgrade: false },
};

const nextConfig: NextConfig = {
  // A self-contained server bundle, so the Docker image needs no node_modules.
  output: "standalone",
  devIndicators: false,
  // Next.js would write an AGENTS.md into the project on every start.
  agentRules: false,
  experimental: { agentUpgrade: false },
  // A second lock: pictures only from this app, and nobody may put it in a frame.
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        {
          key: "Content-Security-Policy",
          value:
            "img-src 'self' data: blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      ],
    },
  ],
};

export default process.env.DEMO_SITE === "1" ? demoSite : nextConfig;
