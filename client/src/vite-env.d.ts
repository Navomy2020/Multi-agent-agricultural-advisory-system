/// <reference types="vite/client" />
declare module '*.yaml?raw' {
  const s: string
  export default s
}
/** "mock" or "real", from api.config.json (set in vite.config.ts) */
declare const __API_MODE__: 'mock' | 'real'
