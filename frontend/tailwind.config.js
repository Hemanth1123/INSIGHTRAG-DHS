/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "rgb(var(--canvas) / <alpha-value>)",
        panel: "rgb(var(--panel) / <alpha-value>)",
        panel2: "rgb(var(--panel2) / <alpha-value>)",
        line: "rgb(var(--line) / <alpha-value>)",
        amber: { 300: "rgb(var(--accent) / <alpha-value>)", 400: "rgb(var(--accent) / <alpha-value>)", 500: "rgb(var(--accent) / <alpha-value>)" },
        ink: {
          100: "rgb(var(--text) / <alpha-value>)", 200: "rgb(var(--text) / <alpha-value>)",
          300: "rgb(var(--muted) / <alpha-value>)", 400: "rgb(var(--muted) / <alpha-value>)",
          500: "rgb(var(--faint) / <alpha-value>)",
        },
      },
      fontFamily: {
        sans: ["Inter Variable", "Inter", "system-ui", "sans-serif"],
        mono: ["ui-monospace", "Cascadia Code", "monospace"],
      },
    },
  },
};
