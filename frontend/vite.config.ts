import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// Mirrors the prod Caddyfile so a built frontend can reach local services
// (the Playwright job serves `pnpm preview` against a real backend):
//   handle /api/*       → backend:8000  (prefix kept)
//   handle_path /agent/* → agent:2024   (prefix stripped)
const proxy = {
  "/api": "http://localhost:8000",
  "/agent": {
    target: "http://localhost:2024",
    rewrite: (requestPath: string) => requestPath.replace(/^\/agent/, ""),
  },
}

export default defineConfig({
  envDir: path.resolve(__dirname, ".."),
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: { proxy },
  preview: { proxy },
})
