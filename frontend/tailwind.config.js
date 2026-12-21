const v = (name) => `var(--${name})`;
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: v("bg"), paper: v("paper"), ink: v("ink"), ink2: v("ink2"), ink3: v("ink3"), line: v("line"),
        acc: v("acc"), "acc-soft": v("acc-soft"), "acc-hover": v("acc-hover"), "acc-ink": v("acc-ink"),
        good: v("good"), bad: v("bad"), warn: v("warn"),
        "good-soft": v("good-soft"), "bad-soft": v("bad-soft"), "warn-soft": v("warn-soft"),
        s2: v("surface2"), s3: v("surface3"),
      },
      borderRadius: { DEFAULT: "6px", lg: "10px" },
      fontFamily: { sans: ['"Public Sans Variable"', "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
