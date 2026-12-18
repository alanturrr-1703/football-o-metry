import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// BACKEND_URL / FRONTEND_PORT let you run against a backend on another port,
// e.g. BACKEND_URL=http://localhost:8090 FRONTEND_PORT=8082 npm run dev
const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8080";
const port = Number(process.env.FRONTEND_PORT ?? 8081);

export default defineConfig({
  plugins: [react()],
  server: {
    host: "localhost",
    port,
    strictPort: true,
    proxy: {
      "/api": backendUrl,
    },
  },
});
