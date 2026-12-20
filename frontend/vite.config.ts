/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The app calls the API with relative URLs ("/api/..."). In Docker, nginx
// forwards /api to Django. In local development (npm run dev on :5173) the
// Vite dev server does the same job, so the browser sees one origin and no
// CORS setup is needed. Override the target with API_PROXY_TARGET if Django
// runs elsewhere.
const apiTarget = process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: {
    // A zone east of UTC, so date bugs that only show up there fail on every
    // machine (CI runners use UTC).
    env: { TZ: "Asia/Kolkata" },
  },
  server: {
    proxy: {
      "/api": { target: apiTarget, changeOrigin: true },
    },
  },
});
