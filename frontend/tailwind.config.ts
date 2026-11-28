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
          '"AK Monument Grotesk"',
          "var(--font-inter)",
          '"Inter"',
          "Arial",
          "sans-serif",
        ],
      },
      colors: {
        tiwa: {
          brand: "#393691",
          stage: "#151438",
          tile: "#23215c",
          white: "#ffffff",
          tint: "#d7d6fa",
          surface: "#ededfc",
          mutedLight: "#4a4878",
          mutedDark: "#c7c6f5",
          mutedBrand: "#d4d3f8",
          border: "#626099",
        },
      },
    },
  },
  plugins: [],
};

export default config;
