import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  // Vercel uses its native Next.js output; Docker self-hosting needs standalone.
  output: process.env.VERCEL ? undefined : "standalone",
  async rewrites() {
    const apiOrigin = process.env.API_PROXY_URL;
    if (!apiOrigin) return [];

    let target: URL;
    try {
      target = new URL(apiOrigin);
    } catch {
      throw new Error("API_PROXY_URL must be an absolute HTTPS URL (HTTP is allowed for localhost development).");
    }
    const localHttp = target.protocol === "http:" && ["localhost", "127.0.0.1"].includes(target.hostname);
    if ((!localHttp && target.protocol !== "https:") || target.username || target.password || target.pathname !== "/" || target.search || target.hash) {
      throw new Error("API_PROXY_URL must be an HTTPS origin without credentials, path, query, or fragment (HTTP localhost is allowed for development).");
    }

    return [{ source: "/api/:path*", destination: `${target.origin}/api/:path*` }];
  },
};

export default nextConfig;
