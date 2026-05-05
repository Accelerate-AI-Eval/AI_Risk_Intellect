import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => ({
  server: {
    host: "::",
    port: 5175,
    hmr: {
      overlay: false,
    },
    proxy: {
      "/api": "http://localhost:8000",
      "/dashboard": "http://localhost:8000",
      "/ingest": "http://localhost:8000",
      "/import": "http://localhost:8000",
      "/admin": "http://localhost:8000",
      "/export": "http://localhost:8000",
      "/extract": "http://localhost:8000",
      "/health": "http://localhost:8000",
      "/articles": "http://localhost:8000",
      "/risks": "http://localhost:8000",
      "/db": "http://localhost:8000",
      "/jobs": "http://localhost:8000",
    },
  },
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
}));
