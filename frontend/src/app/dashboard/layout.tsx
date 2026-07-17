"use client";

import { useState, type ReactNode } from "react";
import { Layout, Menu, Avatar } from "antd";
import {
  DashboardOutlined,
  SettingOutlined,
  BookOutlined,
  ApartmentOutlined,
  FundOutlined,
  ThunderboltOutlined,
  MenuOutlined,
} from "@ant-design/icons";
import { useRouter, usePathname } from "next/navigation";
import { tokens } from "@/styles/design-tokens";

const { Sider, Content, Header } = Layout;

const menuItems = [
  { key: "/dashboard/observability", icon: <FundOutlined />, label: "数据看板" },
  { key: "/dashboard", icon: <DashboardOutlined />, label: "智能对话" },
  { key: "/dashboard/workflow", icon: <ApartmentOutlined />, label: "工作流" },
  { key: "/dashboard/knowledge", icon: <BookOutlined />, label: "知识库" },
  { key: "/dashboard/config", icon: <SettingOutlined />, label: "系统配置" },
];

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const router = useRouter();
  const pathname = usePathname();

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        collapsed={collapsed}
        collapsedWidth={tokens.sidebar.collapsedWidth}
        width={tokens.sidebar.expandedWidth}
        trigger={null}
        theme="light"
        style={{
          borderRight: `1px solid ${tokens.color.borderCard}`,
          background: "#fff",
        }}
      >
        <div
          style={{
            height: 64,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 10,
            padding: "0 16px",
            borderBottom: `1px solid ${tokens.color.borderSubtle}`,
          }}
        >
          <Avatar
            size={collapsed ? 32 : 36}
            style={{
              background: tokens.color.primaryGradient,
              flexShrink: 0,
            }}
            icon={<ThunderboltOutlined />}
          />
          {!collapsed && (
            <span
              style={{
                fontSize: 17,
                fontWeight: 700,
                background: tokens.color.brandGradient,
                WebkitBackgroundClip: "text",
                WebkitTextFillColor: "transparent",
                whiteSpace: "nowrap",
              }}
            >
              缘有智网
            </span>
          )}
        </div>
        <Menu
          mode="inline"
          selectedKeys={[pathname]}
          items={menuItems}
          onClick={({ key }) => router.push(key)}
          style={{
            borderRight: 0,
            marginTop: 8,
            padding: "0 8px",
          }}
        />
      </Sider>
      <Layout style={{ background: tokens.color.pageBg }}>
        <Header
          style={{
            background: "#fff",
            padding: "0 32px",
            height: 56,
            borderBottom: `1px solid ${tokens.color.borderCard}`,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            boxShadow: tokens.shadow.card,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <MenuOutlined
              onClick={() => setCollapsed((prev) => !prev)}
              style={{
                fontSize: 16,
                color: tokens.color.textSecondary,
                cursor: "pointer",
                padding: 4,
              }}
            />
            <span
              style={{
                fontSize: 15,
                fontWeight: 600,
                color: tokens.color.textPrimary,
              }}
            >
              {menuItems.find((m) => m.key === pathname)?.label || "Agent 平台"}
            </span>
            <span
              style={{
                fontSize: 12,
                color: tokens.color.textTertiary,
                padding: "2px 8px",
                background: tokens.color.primaryLight,
                borderRadius: tokens.radius.tag,
              }}
            >
              Multi-Agent 协同架构
            </span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span style={{ fontSize: 13, color: tokens.color.textSecondary }}>
              能源行业智能平台
            </span>
            <Avatar
              size={32}
              style={{ background: tokens.color.primaryGradient, cursor: "pointer" }}
            >
              Y
            </Avatar>
          </div>
        </Header>
        <Content style={{ margin: tokens.spacing.contentMargin, minHeight: 0 }}>
          {children}
        </Content>
      </Layout>
    </Layout>
  );
}
