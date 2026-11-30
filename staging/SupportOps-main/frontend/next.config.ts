import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  devIndicators: false,
  experimental: {
    cpus: 1,
    useTypeScriptCli: false,
    workerThreads: false,
  },
};

export default nextConfig;
