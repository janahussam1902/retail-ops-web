import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API serves the built app at /app; in development Vite proxies the API instead.
export default defineConfig({
  base: "/app/",
  plugins: [react()],
  server: {
    port: 5174,
    proxy: { "/api": process.env.RETAIL_OPS_API ?? "http://localhost:8000" },
  },
  build: {
    outDir: "../src/retail_ops/static/app",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1500,
  },
});
