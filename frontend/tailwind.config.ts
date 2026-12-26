import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        ops: {
          bg: "#090E1A",
          panel: "#0F1627",
          surface: "#151E32",
          elevated: "#1A2540",
          border: "#1E293B",
          borderStrong: "#2B3A55",
          text: "#F1F5F9",
          muted: "#94A3B8",
          dim: "#64748B",
        },
        alert: {
          critical: "#EF4444",
          high: "#F97316",
          medium: "#EAB308",
          safe: "#22C55E",
          info: "#3B82F6",
        },
      },
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "Cascadia Code", "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};
export default config;
