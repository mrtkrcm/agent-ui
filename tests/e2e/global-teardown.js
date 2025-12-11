/**
 * Global teardown for Playwright tests
 * Cleans up the temporary test workspace directory
 */
import fs from 'fs';
import path from 'path';
import os from 'os';

export default async function globalTeardown() {
  const testWorkspaceDir = path.join(os.tmpdir(), 'productive-test');

  try {
    if (fs.existsSync(testWorkspaceDir)) {
      fs.rmSync(testWorkspaceDir, { recursive: true, force: true });
      console.log(`Cleaned up test workspace: ${testWorkspaceDir}`);
    }
  } catch (error) {
    console.warn(`Warning: Could not clean up test workspace: ${error.message}`);
  }
}
