
import type { ThemeConfig } from "antd";
import { theme } from "antd";

export const APP_COLORS = {
  primary: "#2563EB",
  secondary: "#475569",
  success: "#16A34A",
  warning: "#F59E0B",
  error: "#DC2626",

  background: "#F5F7FA",
  surface: "#FFFFFF",
  surfaceSecondary: "#F8FAFC",

  text: "#1E293B",
  textSecondary: "#64748B",
  border: "#E2E8F0",

  sidebar: "#FFFFFF",
  sidebarText: "#475569",
  sidebarActive: "#EFF6FF",
};

export const APP_THEME: ThemeConfig = {
  algorithm: theme.defaultAlgorithm,

  token: {
    colorPrimary: APP_COLORS.primary,
    colorInfo: APP_COLORS.primary,
    colorSuccess: APP_COLORS.success,
    colorWarning: APP_COLORS.warning,
    colorError: APP_COLORS.error,

    colorBgLayout: APP_COLORS.background,
    colorBgContainer: APP_COLORS.surface,
    colorBgElevated: APP_COLORS.surface,

    colorText: APP_COLORS.text,
    colorTextSecondary: APP_COLORS.textSecondary,
    colorBorder: APP_COLORS.border,

    borderRadius: 8,
    borderRadiusLG: 12,
    controlHeight: 40,

    fontFamily: "Inter, Arial, sans-serif",
    fontSize: 14,
  },

  components: {
    Button: {
      primaryShadow: "none",
      borderRadius: 8,
      controlHeight: 40,
    },

    Card: {
      borderRadiusLG: 12,
    },

    Input: {
      borderRadius: 8,
      controlHeight: 40,
    },

    Select: {
      borderRadius: 8,
      controlHeight: 40,
    },

    Menu: {
      itemBorderRadius: 8,
    },

    Table: {
      headerBg: "#F8FAFC",
      borderColor: APP_COLORS.border,
    },
  },
};
/// блокировка клавиш, камера проверка один ли человек в кадре