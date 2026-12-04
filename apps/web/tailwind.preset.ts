import type { Config } from "tailwindcss";
const c = (v: string) => `rgb(var(--${v}) / <alpha-value>)`;
// Use logical utilities only (ms-*, me-*, ps-*, pe-*, text-start/end). Never left/right.
export default {
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        navy: c("navy"), primary: c("primary"), accent: c("accent"),
        background: c("bg"), surface: c("surface"), border: c("border"),
        foreground: c("text"), muted: c("text-muted"),
        success: c("success"), warning: c("warning"), danger: c("danger"),
      },
      fontFamily: { heading: ["var(--font-cairo)", "system-ui"], body: ["var(--font-tajawal)", "var(--font-cairo)", "system-ui"] },
      borderRadius: { card: "16px", control: "12px" },
      boxShadow: { 1: "var(--shadow-1)", 2: "var(--shadow-2)", 3: "var(--shadow-3)" },
      minHeight: { tap: "48px", scan: "56px" },
      screens: { xs: "320px", sm: "640px", lg: "1024px" },
    },
  },
} satisfies Partial<Config>;
