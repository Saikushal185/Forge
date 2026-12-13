import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
const proxy = Object.fromEntries(
  ["erp", "graph", "agent", "impact", "recovery", "approval"].map((name, i) => {
    const prefix = "/api/" + name;
    return [
      prefix,
      {
        target: "http://127.0.0.1:" + (8042 + i),
        rewrite: (path) => path.slice(prefix.length),
      },
    ];
  }),
);
const config = { proxy, host: "127.0.0.1", port: 5173, strictPort: true };
export default defineConfig({
  plugins: [react()],
  server: config,
  preview: config,
});
