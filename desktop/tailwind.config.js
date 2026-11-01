/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      colors: {
        // nền tối nhiều lớp
        ink: {
          900: "#0b0d14",
          850: "#0f121b",
          800: "#141824",
          750: "#1a1f2e",
          700: "#222838",
          600: "#2c3348",
          500: "#3a4258",
        },
        // tím thương hiệu (accent chính)
        brand: {
          50: "#f3f0ff",
          100: "#e9e3ff",
          200: "#d5c8ff",
          300: "#b69dff",
          400: "#9b74ff",
          500: "#8b5cf6",
          600: "#7c3aed",
          700: "#6d28d9",
          800: "#5b21b6",
          900: "#4c1d95",
        },
        cyan: {
          400: "#22d3ee",
          500: "#06b6d4",
        },
      },
      backgroundImage: {
        "brand-gradient": "linear-gradient(135deg, #8b5cf6 0%, #6d28d9 50%, #4c1d95 100%)",
        "brand-glow": "radial-gradient(1200px 600px at 20% -10%, rgba(139,92,246,.18), transparent 60%)",
        "card-sheen": "linear-gradient(180deg, rgba(255,255,255,.03), rgba(255,255,255,0))",
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(139,92,246,.25), 0 8px 30px rgba(124,58,237,.20)",
        card: "0 1px 0 rgba(255,255,255,.03) inset, 0 8px 24px rgba(0,0,0,.35)",
      },
      borderRadius: {
        xl2: "1rem",
      },
      keyframes: {
        "fade-up": {
          "0%": { opacity: 0, transform: "translateY(6px)" },
          "100%": { opacity: 1, transform: "translateY(0)" },
        },
        shimmer: {
          "100%": { transform: "translateX(100%)" },
        },
      },
      animation: {
        "fade-up": "fade-up .3s ease both",
        shimmer: "shimmer 1.5s infinite",
      },
    },
  },
  plugins: [],
};
