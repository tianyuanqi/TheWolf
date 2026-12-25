import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

const local = {
  host: "127.0.0.1", port: 5173, strictPort: true, cors: false,
  headers: { "Content-Security-Policy": "frame-ancestors 'none'", "Cache-Control": "no-store" },
  proxy: { "/api/": { target: "http://127.0.0.1:8000", changeOrigin: true } },
};

export default defineConfig({
  plugins: [react()],
  server: {
    ...local,
    fs: { strict: true, allow: [fileURLToPath(new URL(".", import.meta.url))],
      deny: ["**/.local-data/**", "**/.git/**", "**/.env*", "**/*.licence", "**/*.pem"] },
  },
  preview: local,
});
