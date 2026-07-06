import path from "path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const getAllowedHosts = () => {
  const hostsEnv = process.env.VITE_ALLOWED_HOSTS;
  if (hostsEnv) {
    return hostsEnv.split(',').map(host => host.trim());
  }
  // Default fallback hosts
  return ['<ui-app-nonprod>.azurewebsites.net', '<ui-app-qa>.azurewebsites.net'];
};

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { 
    host: '0.0.0.0', 
    allowedHosts: getAllowedHosts()
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
});
