import { resolve } from "node:path";
import { defineConfig } from "vite";

const here = import.meta.dirname;

// Dev server for the review harness in card/demo (npm run demo).
export default defineConfig({
  root: resolve(here, "demo"),
  server: {
    port: 5180,
    strictPort: true,
    open: false,
    fs: { allow: [resolve(here), resolve(here, "../custom_components/xiaomi_humidifier_p3/frontend")] },
  },
});
