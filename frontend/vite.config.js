import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "localhost",
    port: 8081,
    strictPort: true,
    proxy: {
      "/api": "http://localhost:8080",
    },
  },
});
