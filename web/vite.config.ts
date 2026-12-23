import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // `npm run dev` serves the pages and passes API calls to `python -m api.main`.
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": "http://127.0.0.1:8001" } },
  build: { chunkSizeWarningLimit: 800 },
  test: { environment: "jsdom", include: ["src/**/*.test.tsx"] },
});
