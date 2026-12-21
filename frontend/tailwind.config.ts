import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        sidebar: "var(--bg-sidebar)",
        surface: "var(--bg-surface)",
        elevated: "var(--bg-elevated)",
        "border-hairline": "var(--border-hairline)",
        "border-hover": "var(--border-hover)",
        fg: "var(--text-primary)",
        "fg-secondary": "var(--text-secondary)",
        "fg-muted": "var(--text-muted)",
        "cta-bg": "var(--cta-bg)",
        "cta-fg": "var(--cta-fg)",
        "cta-hover": "var(--cta-hover)",
        accent: "#635BFF",
        "accent-soft": "#818CF8",
        rose: {
          DEFAULT: "#F43F5E",
        },
        emerald: {
          DEFAULT: "#10B981",
        },
        amber: {
          DEFAULT: "#F59E0B",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        card: "var(--shadow-card)",
      },
    },
  },
  plugins: [],
};

export default config;
