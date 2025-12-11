import { defineConfig } from '@playwright/test';
import path from 'path';
import os from 'os';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// Use a temp directory for test workspace to avoid polluting the real workspace
const testWorkspaceDir = path.join(os.tmpdir(), 'productive-test');
const testWorkspaceFile = path.join(testWorkspaceDir, 'workspace.json');

// Path to the python in the virtualenv
const pythonPath = path.join(__dirname, 'env312', 'bin', 'python');

export default defineConfig({
  testDir: './tests/e2e',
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
    command: `mkdir -p "${testWorkspaceDir}" && cd backend && "${pythonPath}" main.py --port 8766 --no-browser --workspace "${testWorkspaceFile}"`,
    url: 'http://localhost:8766',
    reuseExistingServer: !process.env.CI,
    timeout: 30000,
  },
  // Clean up temp workspace after tests
  globalTeardown: './tests/e2e/global-teardown.js',
});
