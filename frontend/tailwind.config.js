/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        "studio-bg": "var(--kp-studio-bg)",
        paper: "var(--kp-paper)",
        "paper-deep": "var(--kp-paper-deep)",
        ink: "var(--kp-ink)",
        "stage-surface": "var(--kp-stage-2)",
        "ink-soft": "var(--kp-ink-soft)",
        "ink-line": "var(--kp-ink-line)",
        vermilion: "var(--kp-vermilion)",
        "vermilion-deep": "var(--kp-vermilion-deep)",
        "chili-gold": "var(--kp-chili-gold)",
        jade: "var(--kp-jade)",
        cream: "var(--kp-cream)",
      },
      fontFamily: {
        "serif-cn": ["'Noto Serif SC'", "'Songti SC'", "'STSong'", "serif"],
        "sans-cn": ["'Noto Sans SC'", "'PingFang SC'", "'Microsoft YaHei'", "sans-serif"],
        mono: ["'JetBrains Mono'", "'SF Mono'", "Menlo", "monospace"],
      },
      borderRadius: {
        stage: "22px",
        card: "16px",
        btn: "14px",
      },
      boxShadow: {
        stage: "0 24px 48px -30px rgba(27, 20, 18, 0.55)",
      },
    },
  },
  plugins: [],
};
