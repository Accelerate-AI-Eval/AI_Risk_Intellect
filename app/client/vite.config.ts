import { defineConfig } from "vite";
import react from "@vitejs/plugin-react-swc";
import path from "path";
import type { IncomingMessage } from "http";

const SPA_ROUTE_PREFIXES = [
  "/dashboard",
  "/jobs",
  "/risks",
  "/articles",
  "/review",
  "/settings",
  "/admin",
];

/**
 * Serve SPA routes from Vite for browser document requests so React Router
 * (and auth guard) controls access. Keep API/XHR requests proxied to FastAPI.
 */
function bypassSpaDocumentRoute(req: IncomingMessage) {
  const pathOnly = (req.url ?? "").split("?")[0] ?? "";
  const fetchDest = String(req.headers["sec-fetch-dest"] ?? "");
  const acceptHeader = String(req.headers.accept ?? "");
  const isDocumentRequest = fetchDest === "document";
  const acceptsHtml = acceptHeader.includes("text/html");
  const isSpaPagePath = SPA_ROUTE_PREFIXES.some((prefix) =>
    pathOnly.startsWith(prefix)
  );

  if ((isDocumentRequest || acceptsHtml) && isSpaPagePath) {
    return "/index.html";
  }
}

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
      "/dashboard": {
        target: "http://localhost:8000",
        changeOrigin: true,
        bypass: bypassSpaDocumentRoute,
      },
      "/ingest": "http://localhost:8000",
      "/import": "http://localhost:8000",
      "/admin": {
        target: "http://localhost:8000",
        changeOrigin: true,
        bypass: bypassSpaDocumentRoute,
      },
      "/export": "http://localhost:8000",
      "/extract": "http://localhost:8000",
      "/health": "http://localhost:8000",
      "/articles": {
        target: "http://localhost:8000",
        changeOrigin: true,
        bypass: bypassSpaDocumentRoute,
      },
      "/risks": {
        target: "http://localhost:8000",
        changeOrigin: true,
        bypass: bypassSpaDocumentRoute,
      },
      "/db": "http://localhost:8000",
      "/jobs": {
        target: "http://localhost:8000",
        changeOrigin: true,
        bypass: bypassSpaDocumentRoute,
      },
    },
  },
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
}));
