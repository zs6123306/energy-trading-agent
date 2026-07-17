import type { Metadata } from "next";
import "./globals.css";
import { AntdProvider } from "@/components/antd-provider";

export const metadata: Metadata = {
  title: "缘有智网 Agent 平台",
  description: "面向能源行业的 Multi-Agent 协同架构",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body>
        <AntdProvider>{children}</AntdProvider>
      </body>
    </html>
  );
}
