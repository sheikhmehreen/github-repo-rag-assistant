import type { Config } from "tailwindcss";
import typography from "@tailwindcss/typography";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17212b",
        muted: "#6d7885",
        canvas: "#f5f7f8",
        line: "#e5e9ec",
        brand: {
          DEFAULT: "#167d68",
          dark: "#0f5f50",
          pale: "#e6f4f0",
        },
      },
      boxShadow: {
        panel: "0 16px 50px rgba(27, 45, 54, 0.07)",
      },
      fontFamily: {
        sans: ["var(--font-geist-sans)", "Arial", "sans-serif"],
        mono: ["var(--font-geist-mono)", "monospace"],
      },
    },
  },
  plugins: [typography],
};

export default config;
