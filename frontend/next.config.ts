import type { NextConfig } from "next";

// When API_PROXY_TARGET is set (e.g. on Vercel, to the Render API origin), the
// browser calls same-origin /api/* and Next forwards it to the API. The session
// cookie is then first-party, so it is not dropped as a cross-site cookie.
const proxyTarget = process.env.API_PROXY_TARGET?.trim().replace(/\/+$/, "");
if (proxyTarget && !/^https?:\/\/[^/]+$/.test(proxyTarget)) {
  throw new Error("API_PROXY_TARGET must be an origin such as https://api.example.com (no path)");
}

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  output: "standalone",
  env: {
    NEXT_PUBLIC_API_BASE: proxyTarget ? "" : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"),
  },
  async rewrites() {
    return proxyTarget ? [{ source: "/api/:path*", destination: `${proxyTarget}/api/:path*` }] : [];
  },
};

export default nextConfig;
