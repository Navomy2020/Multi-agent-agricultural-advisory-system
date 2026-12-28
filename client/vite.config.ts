import { defineConfig, type ProxyOptions } from 'vite'
import react from '@vitejs/plugin-react'      // keep whatever your file already has
import { VitePWA } from 'vite-plugin-pwa'
import apiConfig from './api.config.json' with { type: 'json' }

// api.config.json is the only place that holds a server address.
const mode = apiConfig.mode as 'mock' | 'real'
const target = apiConfig.urls[mode]
if (!target) throw new Error(`api.config.json: "mode" must be "mock" or "real", not "${apiConfig.mode}"`)

// Mode "real" (Day 11): only these routes go to the real server (/health/plan since Day 13). Everything else
// (followup, escalate, farmers, fields) stays on the mock, which must then run too (npm run mock:plans).
const REAL_ROUTES = '^/api/(healthz|health/(diagnose|answer|cases|plan)(/|$))'
const forward = { changeOrigin: true, rewrite: (p: string) => p.replace(/^\/api/, '') }
const proxy: Record<string, ProxyOptions> = mode === 'real'
  ? {
      [REAL_ROUTES]: { target, ...forward, timeout: 120000, proxyTimeout: 120000 },
      '/api': { target: apiConfig.urls.mock, ...forward },       // order matters: the first match wins
    }
  : { '/api': { target, ...forward } }

export default defineConfig({
  define: { __API_MODE__: JSON.stringify(mode) },   // only the word, shown by ServerStatus; the address stays on the laptop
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
    host: true,                                         // reachable from a phone on the same Wi-Fi
    proxy,
  },
})