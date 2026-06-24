import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  base: '/coding/',
  plugins: [vue()],
  server: {
    port: 3000,
    proxy: {
      '/coding/api': {
        target: 'http://127.0.0.1:9527',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/coding\/api/, '/api'),
      },
      '/coding': {
        target: 'http://127.0.0.1:9527',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/coding/, ''),
      },
    }
  }
})
