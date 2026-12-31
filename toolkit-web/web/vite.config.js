import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发期把 /api、/download 代理到后端 :8000（前后端分离）
export default defineConfig({
  envPrefix: "VITE_CREATION_PROJECTS",
  resolve: { dedupe: ['vue', 'vue-router', 'pinia', 'element-plus'] },
  plugins: [vue()],
  server: {
    fs: { deny: ["**/.private/**", "**/.env*", "**/*.{crt,pem,key,pfx}", "**/.git/**", "**/deploy.env*"] },
    port: 5173,
    proxy: {
      '/api': 'http://localhost:8000',
      '/openapi': 'http://localhost:8000',
      '/download': 'http://localhost:8000',
    },
  },
  build: { sourcemap: false, outDir: 'dist', emptyOutDir: true },
})
