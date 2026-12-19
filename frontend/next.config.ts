import type { NextConfig } from "next";

const backendInternalUrl = process.env.BACKEND_INTERNAL_URL?.replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  output: "standalone",
  async rewrites() {
    if (!backendInternalUrl) return [];
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendInternalUrl}/api/:path*`,
      },
      {
        source: "/auth/:path*",
        destination: `${backendInternalUrl}/auth/:path*`,
      },
      {
        source: "/health",
        destination: `${backendInternalUrl}/health`,
      },
    ];
  },
};

export default nextConfig;
