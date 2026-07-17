import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  transpilePackages: ["react-markdown", "remark-gfm", "@ant-design/charts", "@ant-design/plots"],
};

export default nextConfig;
