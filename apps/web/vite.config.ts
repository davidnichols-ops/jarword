import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        // Split vendor libraries into separate chunks so the first load
        // (document view) only fetches what it needs. Heavy view-specific
        // deps (React Flow, Fortune-sheet) are loaded on demand via
        // React.lazy in App.tsx.
        manualChunks(id) {
          if (!id.includes('node_modules')) return
          // Check scoped packages first — @tiptap/react and
          // @fortune-sheet/react contain "/react/" and would be
          // misclassified if the react check came first.
          if (id.includes('/@xyflow/')) return 'vendor-reactflow'
          if (id.includes('/@fortune-sheet/')) return 'vendor-fortune'
          if (id.includes('/@tiptap/')) return 'vendor-tiptap'
          if (id.includes('/katex/')) return 'vendor-katex'
          if (id.includes('/cmdk/')) return 'vendor-cmdk'
          if (id.includes('/lucide-react/')) return 'vendor-lucide'
          if (id.includes('/react-resizable-panels/')) return 'vendor-panels'
          // Match the bare "react" and "react-dom" packages (not scoped
          // packages that happen to contain "/react/" in their path).
          if (id.includes('/node_modules/react/') || id.includes('/node_modules/react-dom/')) {
            return 'vendor-react'
          }
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test-setup.ts'],
  },
})
