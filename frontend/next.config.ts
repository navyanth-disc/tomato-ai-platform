import type { NextConfig } from "next";

const BFF_INTERNAL_URL = process.env.BFF_INTERNAL_URL;

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    if (!BFF_INTERNAL_URL) return [];
    return [
      {
        source: "/api/bff/:path*",
        destination: `${BFF_INTERNAL_URL}/api/bff/:path*`,
      },
    ];
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;
