"use client";

import { ConfigProvider, App } from "antd";
import zhCN from "antd/locale/zh_CN";
import type { ReactNode } from "react";
import { tokens } from "@/styles/design-tokens";

export function AntdProvider({ children }: { children: ReactNode }) {
  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: tokens.color.primary,
          colorSuccess: tokens.color.success,
          colorInfo: tokens.color.info,
          colorError: tokens.color.danger,
          colorWarning: tokens.color.warning,
          colorBgContainer: tokens.color.cardBg,
          colorBgLayout: tokens.color.pageBg,
          colorText: tokens.color.textPrimary,
          colorTextSecondary: tokens.color.textSecondary,
          colorTextTertiary: tokens.color.textTertiary,
          colorBorder: tokens.color.borderCard,
          colorBorderSecondary: tokens.color.borderSubtle,
          borderRadius: tokens.radius.card,
          borderRadiusSM: tokens.radius.tag,
          lineHeight: 1.6,
          boxShadow: tokens.shadow.card,
          boxShadowSecondary: tokens.shadow.card,
        },
        components: {
          Card: {
            paddingLG: tokens.spacing.cardPaddingLG,
            padding: tokens.spacing.cardPadding,
            borderRadiusLG: tokens.radius.card,
          },
          Table: {
            headerBg: tokens.color.tableRowAlt,
            cellPaddingBlock: 10,
            cellPaddingInline: 16,
            borderColor: tokens.color.borderSubtle,
            headerBorderRadius: tokens.radius.card,
          },
          Layout: {
            headerBg: tokens.color.cardBg,
            siderBg: tokens.color.cardBg,
            bodyBg: tokens.color.pageBg,
          },
          Button: {
            primaryShadow: "none",
            defaultShadow: "none",
            borderRadius: tokens.radius.card,
          },
          Menu: {
            itemBorderRadius: tokens.radius.card,
            itemMarginInline: 8,
          },
          Tag: {
            borderRadiusSM: tokens.radius.tag,
          },
          Input: {
            borderRadius: tokens.radius.input,
          },
          Select: {
            borderRadius: tokens.radius.input,
          },
        },
      }}
    >
      <App>{children}</App>
    </ConfigProvider>
  );
}
