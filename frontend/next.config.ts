import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // self-contained server in .next/standalone, used by the production Docker image
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  // It covered the theme button. Errors still appear.
  devIndicators: false,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
