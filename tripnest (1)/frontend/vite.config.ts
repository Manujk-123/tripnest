import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// In development, /api calls are forwarded to the FastAPI server on port 7000.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:7000" } },
  test: { environment: "node" },
});
