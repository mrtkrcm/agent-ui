import { defineConfig } from '@playwright/test';
import path from 'path';
import os from 'os';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const projectRoot = path.dirname(__dirname);

// Use a temp directory for test data to avoid polluting the real workspace
const testDataDir = path.join(os.tmpdir(), 'productive-test');

export default defineConfig({
  testDir: './e2e',
  // Run tests serially to avoid race conditions with shared server state
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: 'html',
  use: {
    baseURL: 'http://localhost:8766',
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { browserName: 'chromium' },
    },
  ],
  webServer: {
    command: `mkdir -p "${testDataDir}" && cd "${projectRoot}" && source env312/bin/activate && cd backend && python main.py --port 8766 --no-browser --data-dir "${testDataDir}"`,
    url: 'http://localhost:8766',
    reuseExistingServer: !process.env.CI,
    timeout: 30000,
  },
  // Clean up temp workspace after tests
  globalTeardown: './e2e/global-teardown.js',
});
