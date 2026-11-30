import type { Config } from "tailwindcss";

export default {
  content: ["./public/index.html", "./src/**/*.ts"],
  corePlugins: { preflight: false },
  theme: { extend: {} },
  plugins: [],
} satisfies Config;
