import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import process from "node:process";

export default defineConfig(() => {
  // Existing process environment values are available while Vite evaluates config.
  // Source: https://vite.dev/config/#using-environment-variables-in-config
  const apiPort = process.env.CW_TEST_API_PORT ?? "8765";
  const proxy = {
    "/api": {
      target: `http://127.0.0.1:${apiPort}`,
      changeOrigin: false,
    },
  };

  return {
    plugins: [react()],
    server: {
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      proxy,
    },
    preview: {
      host: "127.0.0.1",
      port: 4173,
      strictPort: true,
      proxy,
    },
  };
});
