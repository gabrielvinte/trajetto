/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        blue: {
          50: "#f3f3fb",
          100: "#e6e6f5",
          200: "#ccccec",
          300: "#a6a6d9",
          400: "#7575bf",
          500: "#4545a2",
          600: "#1f1f85",
          700: "#000066",
          800: "#000052",
          900: "#00003d",
          950: "#000029",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      boxShadow: {
        panel: "0 24px 70px rgba(2, 6, 23, 0.08)",
        float: "0 30px 90px rgba(15, 23, 42, 0.16)",
      },
    },
  },
  plugins: [],
};
