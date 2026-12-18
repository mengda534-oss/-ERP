import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const root = fileURLToPath(new URL('../', import.meta.url))
  const { API_PROXY_TARGET } = loadEnv(mode, root, 'API_PROXY_TARGET')
  return {
    plugins: [vue()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      strictPort: true,
      proxy: { '/api': API_PROXY_TARGET || 'http://127.0.0.1:8000' },
    },
  }
})
