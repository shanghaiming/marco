import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#0a0e17",
        surface: "#131826",
        border: "#262d3f",
        text: "#e6e8ed",
        muted: "#8a93a6",
        accent: "#5eead4",
        accent2: "#fbbf24",
        danger: "#f87171",
      },
      fontFamily: {
        mono: ["JetBrains Mono", "Menlo", "monospace"],
        sans: ["Inter", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;
