import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

export default defineConfig({
  base: './',
  plugins: [react()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: { port: 5191, strictPort: true },
  preview: { port: 5192, strictPort: true },
  test: { include: ['tests/**/*.test.ts'], environment: 'node' },
});
