// SPDX-License-Identifier: AGPL-3.0-or-later

/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// The Tauri shell loads http://localhost:5173 in development and app/dist in a
// release (src-tauri/tauri.conf.json), so the port is fixed.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  // public/scheme.js comes from Fairfold with the rest of src/fairfold/.
  publicDir: 'src/fairfold/public',
  clearScreen: false,
  server: {
    port: 5173,
    strictPort: true,
    // pnpm dev:engine passes calls under /engine to an engine started by hand.
    proxy: process.env['TALLY_ENGINE_URL']
      ? { '/engine': { target: process.env['TALLY_ENGINE_URL'], changeOrigin: true, rewrite: (path) => path.replace(/^\/engine/, '') } }
      : undefined,
  },
  // A desktop app loads from disk, so one larger chunk costs nothing on a network.
  build: { target: 'es2023', outDir: 'dist', emptyOutDir: true, chunkSizeWarningLimit: 1200 },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}', 'packages/*/src/**/*.test.ts'],
    setupFiles: ['src/test/setup.ts'],
    // Long user journeys run twenty or more steps; five seconds is too tight
    // for them on a slow machine (#237).
    testTimeout: 20_000,
  },
});
