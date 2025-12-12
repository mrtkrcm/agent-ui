import { defineConfig } from 'vitest/config';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const projectRoot = path.dirname(__dirname);

export default defineConfig({
  test: {
    environment: 'jsdom',
    globals: true,
    root: projectRoot,
    include: ['tests/frontend/**/*.test.js'],
    setupFiles: ['tests/frontend/setup.js'],
  },
});
