import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig(({ command }) => {
  // The whole import.meta.env object ends up in the bundle, so blank the local debug token for builds (process env beats .env files).
  if (command === "build") process.env.VITE_APPCHECK_DEBUG_TOKEN = "";
  return {
  plugins: [react(), tailwindcss()],
  server: { port: 5173 },
  build: { rolldownOptions: { input: ["index.html", "appcheck-bridge.html"] } },
  };
});
