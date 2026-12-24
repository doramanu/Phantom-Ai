import type { NextConfig } from "next";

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

export default nextConfig;
