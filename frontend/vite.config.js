import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    outDir: '../backend/static',
    emptyOutDir: true,
    rollupOptions: {
      output: {
        // Libraries apart: they change less often than the app, and highlight.js only serves code.
        manualChunks: (id) =>
          id.includes('node_modules/highlight.js') ? 'highlight' : id.includes('node_modules/react') ? 'react' : undefined,
      },
    },
  },
  server: { port: 5173, proxy: { '/api': 'http://localhost:8000' } },
})
