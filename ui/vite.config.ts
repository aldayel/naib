// Vite configuration. In development the browser talks to Vite, and Vite forwards
// /api and /config to the Python backend, so the UI never needs a backend URL or a key.
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const BACKEND = "http://localhost:8765";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": BACKEND,
      "/config": BACKEND,
    },
  },
});
