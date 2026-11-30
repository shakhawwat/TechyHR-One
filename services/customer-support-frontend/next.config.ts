import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  basePath: "/customer-support",
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  devIndicators: false,
  experimental: {
    cpus: 1,
    workerThreads: false,
  },
};

export default nextConfig;
