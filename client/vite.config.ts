import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'      // keep whatever your file already has
import { VitePWA } from 'vite-plugin-pwa'

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      workbox: { globPatterns: ['**/*.{js,css,html,svg,woff2}'] },   // woff2: the Malayalam font works offline
      manifest: {
        name: 'Krishimitra',
        short_name: 'Krishimitra',
        start_url: '/',
        display: 'standalone',
        background_color: '#ffffff',
        theme_color: '#2e7d32',
        icons: [],
      },
    }),
  ],
  server: {
    proxy: {
      '/api': {
        // The mock by default. Real server: set API_TARGET=http://127.0.0.1:8000 before npm run dev.
        target: process.env.API_TARGET ?? 'http://[::1]:4010',
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ''),
      },
    },
  },
})