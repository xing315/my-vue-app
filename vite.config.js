import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueDevTools from 'vite-plugin-vue-devtools'

const quantApiPort = process.env.QUANT_API_PORT || '8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    vue(),
    vueDevTools(),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    },
  },
  server: {
    host: '127.0.0.1', // 强制使用 IP 地址而不是 localhost
    port: 5173,        // 可选：指定端口
    proxy: {
      '/api/quant': `http://127.0.0.1:${quantApiPort}`
    },
  },
  test: { environment:'jsdom' }
})
