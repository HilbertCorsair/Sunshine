import react from '@vitejs/plugin-react-swc';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  // development: pnpm start, beside a running `sunshine --no-browser`
  server: { proxy: { '/api': 'http://127.0.0.1:8050' } },
  build: {
    outDir: '../sunshine/static',
    emptyOutDir: true,
    chunkSizeWarningLimit: 3000,
  },
});
