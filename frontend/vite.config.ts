import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: {
    rollupOptions: {
      output: {
        manualChunks: (id) => {
          if (!id.includes('node_modules')) return undefined
          const normalized = id.replace(/\\/g, '/')
          if (normalized.includes('recharts') || normalized.includes('d3-')) return 'vendor-charts'
          if (normalized.includes('@radix-ui')) return 'vendor-radix'
          if (normalized.includes('framer-motion')) return 'vendor-motion'
          if (normalized.includes('@tanstack')) return 'vendor-query'
          if (
            /node_modules\/(react|react-dom|scheduler|react-router|react-router-dom|@remix-run|use-sync-external-store|react-is|cookie|set-cookie-parser)\//.test(
              normalized,
            )
          ) {
            return 'vendor-react'
          }
          return 'vendor'
        },
      },
    },
  },
  server: {
    port: 5173,
    host: '0.0.0.0',
    watch: {
      usePolling: true,
    },
    proxy: {
      '/api': {
        target: process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
})
