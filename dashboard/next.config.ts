import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  serverExternalPackages: ["better-sqlite3"],
  // Synced folders can leave duplicate or offloaded Turbopack metadata.
  experimental: { turbopackFileSystemCacheForDev: false },
};

export default nextConfig;
