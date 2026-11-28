import { defineConfig, type Plugin } from 'vite'
import fs from 'fs'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import path from 'path'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

/** Demo build: ship the exported snapshot (scripts/export_static_demo.py) as /demo. */
function demoData(): Plugin {
  return {
    name: 'thermascope-demo-data',
    apply: 'build',
    closeBundle() {
      const src = path.resolve(__dirname, 'demo-data')
      if (!fs.existsSync(path.join(src, 'demo-index.json'))) {
        throw new Error('demo-data/ is missing: run `py -m scripts.export_static_demo` first')
      }
      fs.cpSync(src, path.resolve(__dirname, 'dist', 'demo'), { recursive: true })
    },
  }
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), ...(mode === 'demo' ? [demoData()] : [])],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: `http://127.0.0.1:${process.env.THERMASCOPE_API_PORT ?? '8000'}`,
        changeOrigin: true,
      },
    },
  },
}))
