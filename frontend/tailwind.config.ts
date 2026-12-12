import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "var(--font-inter)",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        display: ["var(--font-display)", "var(--font-inter)", "sans-serif"],
        mono: ["var(--font-mono)", "Fira Code", "ui-monospace", "monospace"],
      },
      colors: {
        background: "var(--background)",
        foreground: "var(--foreground)",
        card: {
          DEFAULT: "var(--card)",
          foreground: "var(--card-foreground)",
        },
        primary: {
          DEFAULT: "var(--primary)",
          foreground: "var(--primary-foreground)",
        },
        secondary: {
          DEFAULT: "var(--secondary)",
          foreground: "var(--secondary-foreground)",
        },
        muted: {
          DEFAULT: "var(--muted)",
          foreground: "var(--muted-foreground)",
        },
        accent: {
          DEFAULT: "var(--accent)",
          foreground: "var(--accent-foreground)",
        },
        destructive: {
          DEFAULT: "var(--destructive)",
          foreground: "var(--destructive-foreground)",
        },
        border: "var(--border)",
        input: "var(--input)",
        ring: "var(--ring)",
        tiwa: {
          brand: "#3B3E95",
          brandHover: "#2B2E73",
          brandSoft: "#EEF2FF",
          secondary: "#4F6BED",
          accent: "#F59E0B",
          stage: "#0F172A",
          tile: "#1E293B",
          white: "#FFFFFF",
          canvas: "#F4F6FA",
          subtle: "#F1F5F9",
          tint: "#EEF2FF",
          surface: "#F1F5F9",
          mutedLight: "#64748B",
          mutedDark: "#94A3B8",
          mutedBrand: "#C7D2FE",
          border: "#E2E8F0",
          borderStrong: "#CBD5E1",
        },
      },
    },
  },
  plugins: [],
};

export default config;
