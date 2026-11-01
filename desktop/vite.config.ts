import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base './' để Electron load được qua file:// khi đóng gói
export default defineConfig({
  plugins: [react()],
  base: "./",
  server: {
    port: 5219,
    strictPort: true,
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
  },
});
