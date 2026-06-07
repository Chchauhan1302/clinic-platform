import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // usePolling: bind-mounted source on Windows/Docker doesn't emit inotify
  // events, so polling is needed for hot-reload inside the container.
  server: { port: 3000, host: true, watch: { usePolling: true } },
});
