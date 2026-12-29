import type { NextConfig } from "next";

const csp = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline' https://challenges.cloudflare.com",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob: https://*.supabase.co",
  "media-src 'self' blob: https://*.supabase.co",
  "connect-src 'self' https://*.supabase.co https://challenges.cloudflare.com",
  "frame-src https://challenges.cloudflare.com",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

// Server-side only proxy target (never exposed in client bundle).
// Production uses Nginx/Caddy same-origin routing; this rewrite helps standalone Next runs.
const internalApiOrigin = process.env.INTERNAL_API_ORIGIN;

const nextConfig: NextConfig = {
  // Enabled in Linux Docker builds (NEXT_STANDALONE=1); skipped on unprivileged Windows hosts
  ...(process.env.NEXT_STANDALONE === "1" ? { output: "standalone" as const } : {}),
  // Never ship browser source maps in production (protects frontend structure/IP)
  productionBrowserSourceMaps: false,
  poweredByHeader: false,
  reactStrictMode: true,
  async rewrites() {
    if (!internalApiOrigin) return [];
    return [
      {
        source: "/api/:path*",
        destination: `${internalApiOrigin.replace(/\/$/, "")}/api/:path*`,
      },
    ];
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "Content-Security-Policy", value: csp },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=()",
          },
        ],
      },
    ];
  },
};

export default nextConfig;
