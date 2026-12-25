import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// `vite build --mode demo` makes the public demo, for a site with files but no server.
export default defineConfig(({ mode }) => ({
  base: mode === "demo" ? "/fraud-stream/" : "/",
  publicDir: mode === "demo" ? "public-demo" : "public", // from `python -m demo.bundle`
  plugins: [react(), tailwindcss()],
  // `npm run dev` serves the pages and passes API calls to `python -m api.main`.
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": "http://127.0.0.1:8001" } },
  build: { chunkSizeWarningLimit: 800, outDir: mode === "demo" ? "dist-demo" : "dist" },
  worker: { format: "es" },
  test: { environment: "jsdom", include: ["src/**/*.test.tsx"] },
}));
