import { desktopI18nBridge } from './scripts/desktop-i18n-bridge.mjs'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// Tauri 期望前端跑在固定端口；构建产物输出到 dist（由 tauri.conf.json 的 frontendDist 引用）
export default defineConfig({
  envPrefix: "VITE_DISABLE_DL_WORKBENCH",
  resolve: { dedupe: ['vue', 'vue-router', 'pinia', 'element-plus'] },
  plugins: [desktopI18nBridge(), vue()],
  clearScreen: false,
  server: {
    fs: { deny: ["**/.private/**", "**/.env*", "**/*.{crt,pem,key,pfx}", "**/.git/**", "**/deploy.env*"] },
    port: 1420,
    strictPort: true,
    // Rust 编译产物和 sidecar（含 venv、下载数据）不属于前端源码；监听 target 时会撞上
    // cargo 正在写入的 dll 报 EBUSY，直接把 dev server 弄崩
    watch: { ignored: ['**/src-tauri/**', '**/sidecar/**'] },
  },
  // 本地 ASR 用 ES module worker；transformers.js 体积大且自带 wasm，排除预打包避免 optimize 报错
  worker: { format: 'es' },
  optimizeDeps: { exclude: ['@huggingface/transformers'] },
  build: { sourcemap: false,
    outDir: 'dist',
    emptyOutDir: true,
    target: 'es2021',
  },
})
