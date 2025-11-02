import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// vite.config.js (merge into existing config)
export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:3000', // Node backend proxy
        changeOrigin: true,
        secure: false,
      },
    },
  },
});

