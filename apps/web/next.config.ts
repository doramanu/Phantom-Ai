import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // A self-contained server bundle, so the Docker image needs no node_modules.
  output: "standalone",
  devIndicators: false,
};

export default nextConfig;
