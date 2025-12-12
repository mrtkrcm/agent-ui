/**
 * E2E tests for the Productive app
 * Tests critical user flows to ensure the app works end-to-end
 */
import { test, expect } from '@playwright/test';

// Clear workspace before each test to ensure a clean state
test.beforeEach(async ({ request }) => {
  await request.post('/api/workspace/clear');
});

test.describe('App Loading', () => {
  test('should load the main page', async ({ page }) => {
    await page.goto('/');

    // Check page title
    await expect(page).toHaveTitle(/Productive/);

    // Check command center tab exists
    await expect(page.locator('.tab[data-tab-id="0"]')).toBeVisible();
    await expect(page.locator('.tab[data-tab-id="0"] .tab-title')).toContainText('COMMAND');
  });

  test('should have basic page structure', async ({ page }) => {
    await page.goto('/');

    // Check main structural elements
    await expect(page.locator('.tab-bar')).toBeVisible();
    await expect(page.locator('.content-area')).toBeVisible();
    // Check active tab content is visible
    await expect(page.locator('.tab-content.active')).toBeVisible();
  });
});

test.describe('Tab Management', () => {
  test('should create new tabs via + menu', async ({ page }) => {
    await page.goto('/');

    const initialCount = await page.locator('.tab').count();

    // Click the + button
    await page.locator('#newTabBtn').click();

    // Menu should appear
    await expect(page.locator('#newTabMenu')).toHaveClass(/active/);

    // Click agent option
    await page.locator('.menu-item[data-type="agent"]').click();

    // Check new tab was created
    await expect(page.locator('.tab')).toHaveCount(initialCount + 1);
  });

  test('should switch between tabs', async ({ page }) => {
    await page.goto('/');

    // Create a tab via menu
    await page.locator('#newTabBtn').click();
    await page.locator('.menu-item[data-type="code"]').click();

    // The new tab should be active
    await expect(page.locator('.tab').last()).toHaveClass(/active/);

    // Click back to command tab
    await page.locator('.tab[data-tab-id="0"]').click();

    // Command tab should be active
    await expect(page.locator('.tab[data-tab-id="0"]')).toHaveClass(/active/);
  });

  test('should close tabs', async ({ page }) => {
    await page.goto('/');

    // Create a new tab - click menu button and wait for menu item
    await page.locator('#newTabBtn').click();
    await page.waitForTimeout(100);
    await page.locator('.menu-item[data-type="chat"]').click();

    // Count tabs
    const countBefore = await page.locator('.tab').count();
    expect(countBefore).toBeGreaterThan(1);

    // Close the new tab (click the X)
    await page.locator('.tab').last().locator('.tab-close').click();

    // Should have one less tab
    await expect(page.locator('.tab')).toHaveCount(countBefore - 1);
  });
});

test.describe('Settings Panel', () => {
  test('should open and close settings panel', async ({ page }) => {
    await page.goto('/');

    // Click settings button in tab bar
    await page.locator('.tab-bar .settings-btn').click();

    // Panel should be visible
    await expect(page.locator('#settingsPanel')).toHaveClass(/active/);

    // Click cancel to close
    await page.locator('#cancelSettingsBtn').click();

    // Panel should be hidden
    await expect(page.locator('#settingsPanel')).not.toHaveClass(/active/);
  });

  test('should have settings form elements', async ({ page }) => {
    await page.goto('/');
    await page.locator('.tab-bar .settings-btn').click();

    // Check for settings panel content
    await expect(page.locator('#settingsPanel')).toBeVisible();
    // Check for save/cancel buttons
    await expect(page.locator('#saveSettingsBtn')).toBeVisible();
    await expect(page.locator('#cancelSettingsBtn')).toBeVisible();
  });
});

test.describe('Debug Panel', () => {
  test('should open debug panel', async ({ page }) => {
    await page.goto('/');

    // Click debug button in tab bar
    await page.locator('.tab-bar .debug-btn').click();

    // Panel should be visible
    await expect(page.locator('#debugPanel')).toHaveClass(/active/);
  });
});

test.describe('Files Panel', () => {
  test('should open and close files panel', async ({ page }) => {
    await page.goto('/');

    // Click files button
    await page.locator('#filesBtn').click();

    // Panel should be visible
    await expect(page.locator('#filesPanel')).toHaveClass(/active/);
    await expect(page.locator('#filesBtn')).toHaveClass(/active/);

    // Should load file tree
    await page.waitForTimeout(500);
    const treeItems = page.locator('.file-tree-item');
    await expect(treeItems.first()).toBeVisible();

    // Close panel
    await page.locator('#filesPanelClose').click();
    await expect(page.locator('#filesPanel')).not.toHaveClass(/active/);
  });

  test('should have show hidden toggle and refresh button', async ({ page }) => {
    await page.goto('/');

    await page.locator('#filesBtn').click();
    await expect(page.locator('#showHiddenFiles')).toBeVisible();
    await expect(page.locator('#filesRefresh')).toBeVisible();
  });
});

test.describe('Input Fields', () => {
  test('should have input field in command center', async ({ page }) => {
    await page.goto('/');

    // Ensure command tab is active first
    await page.locator('.tab[data-tab-id="0"]').click();
    await page.waitForTimeout(200);

    const input = page.locator('#input-command');
    await expect(input).toBeVisible();
    await expect(input).toHaveAttribute('placeholder', 'Enter message...');
  });

  test('should have input field in new tabs', async ({ page }) => {
    await page.goto('/');

    // Create a chat tab
    await page.locator('#newTabBtn').click();
    await page.locator('.menu-item[data-type="chat"]').click();

    // Wait for tab to be active
    await page.waitForTimeout(500);

    // Find input in the new tab content (allow for different selectors)
    const input = page.locator('.tab-content.active textarea');
    await expect(input).toBeVisible();
  });
});

test.describe('Workspace Persistence', () => {
  test('should persist tabs after reload', async ({ page }) => {
    await page.goto('/');

    // Get initial tab count
    const initialCount = await page.locator('.tab').count();

    // Create tabs via menu
    await page.locator('#newTabBtn').click();
    await page.waitForTimeout(100);
    await page.locator('.menu-item[data-type="agent"]').click();

    // Wait for the new tab to appear
    await expect(page.locator('.tab')).toHaveCount(initialCount + 1, { timeout: 5000 });

    // Wait for debounced save (1s debounce + buffer)
    await page.waitForTimeout(2000);

    // Reload
    await page.reload();
    await page.waitForTimeout(500);

    // Should have at least more than initial (may have extras from other tests)
    const tabCount = await page.locator('.tab').count();
    expect(tabCount).toBeGreaterThanOrEqual(initialCount + 1);
  });
});
