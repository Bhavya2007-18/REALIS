import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react-swc'
import tailwindcss from '@tailwindcss/vite'

const backendProxy = {
  target: 'http://localhost:8000',
  changeOrigin: true,
  secure: false,
}

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
  ],
  server: {
    port: 3000,
    strictPort: true,
    proxy: {
      '/api': backendProxy,
      '/simulate': backendProxy,
      '/health': backendProxy,
    },
  },
})
