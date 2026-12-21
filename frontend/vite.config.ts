import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev server proxies the Python API (uvicorn on :8000); `npm run build` output is served by the API itself.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/icons': 'http://127.0.0.1:8000',
    },
  },
})
