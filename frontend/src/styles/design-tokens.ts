export const tokens = {
  color: {
    primary: "#0EA5E9",
    primaryHover: "#0284C7",
    primaryDeep: "#0369A1",
    primaryLight: "#F0F9FF",
    primaryGradient: "linear-gradient(135deg, #0EA5E9 0%, #10B981 100%)",
    brandGradient: "linear-gradient(135deg, #06B6D4 0%, #10B981 100%)",

    success: "#10B981",
    successLight: "#ECFDF5",

    info: "#6b9fe0",
    infoLight: "#edf4fc",

    warning: "#F59E0B",
    warningLight: "#FFFBEB",

    danger: "#EF4444",
    dangerLight: "#FEF2F2",

    pageBg: "#F8FAFC",
    cardBg: "#ffffff",
    tableRowAlt: "#F8FAFC",
    borderCard: "#E2E8F0",
    borderSubtle: "#F1F5F9",
    textPrimary: "#0F172A",
    textSecondary: "#64748B",
    textTertiary: "#94A3B8",
  },

  radius: {
    card: 12,
    tag: 6,
    input: 8,
    bubble: 16,
  },

  spacing: {
    sectionGap: 32,
    contentMargin: 32,
    cardPadding: 20,
    cardPaddingLG: 24,
  },

  sidebar: {
    collapsedWidth: 72,
    expandedWidth: 220,
  },

  shadow: {
    card: "0 1px 3px rgba(15, 23, 42, 0.04), 0 1px 2px rgba(15, 23, 42, 0.02)",
    cardHover: "0 4px 12px rgba(15, 23, 42, 0.08), 0 2px 4px rgba(15, 23, 42, 0.04)",
    elevated: "0 10px 40px rgba(15, 23, 42, 0.12)",
    input: "0 1px 2px rgba(15, 23, 42, 0.05)",
  },
} as const;
