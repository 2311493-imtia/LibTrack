import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      // Keep the browser's Host header (changeOrigin: false) so the backend's
      // Origin check on /api/auth/refresh and /logout sees a same-origin request.
      "/api": { target: "http://localhost:8000", changeOrigin: false },
    },
  },
})
