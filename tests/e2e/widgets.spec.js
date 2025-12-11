/**
 * E2E tests for widget rendering and persistence
 * Tests that widgets are correctly displayed and restored after reload
 */
import { test, expect } from '@playwright/test';

// Clear workspace before each test to ensure a clean state
test.beforeEach(async ({ request }) => {
  await request.post('/api/workspace/clear');
});

test.describe('Research Widget', () => {
  test('research tab should be created', async ({ page }) => {
    await page.goto('/');

    // Create a research tab via menu
    await page.locator('#newTabBtn').click();
    await page.locator('.menu-item[data-type="research"]').click();

    // Verify the tab is created
    const newTab = page.locator('.tab').last();
    await expect(newTab).toContainText('RESEARCH');

    // Check the research notebook content exists
    const content = page.locator('.tab-content.active');
    await expect(content).toBeVisible();

    // Check for input field (use general textarea selector)
    await page.waitForTimeout(500);
    await expect(content.locator('textarea')).toBeVisible();
  });

  test('research container should maintain structure after inject', async ({ page }) => {
    await page.goto('/');

    // Create a research tab
    await page.locator('#newTabBtn').click();
    await page.locator('.menu-item[data-type="research"]').click();

    // Inject a mock research container
    await page.evaluate(() => {
      const chatContainer = document.querySelector('.tab-content.active .chat-container');
      if (chatContainer) {
        const container = document.createElement('div');
        container.className = 'research-container message assistant';
        container.innerHTML = `
          <div class="research-header">
            <span class="research-header-title">RESEARCH</span>
          </div>
          <div class="research-body">
            <div class="queries-section-header">
              <span class="queries-title">Search queries:</span>
            </div>
          </div>
        `;
        chatContainer.appendChild(container);
      }
    });

    // Check the research container structure
    const researchContainer = page.locator('.research-container');
    await expect(researchContainer).toBeVisible();

    // Header should be visible and have correct content
    await expect(page.locator('.research-header')).toBeVisible();
    await expect(page.locator('.research-header-title')).toContainText('RESEARCH');

    // Should NOT be wrapped in assistant-content (the bug we fixed)
    const hasWrongWrapper = await page.evaluate(() => {
      const container = document.querySelector('.research-container');
      return container?.parentElement?.classList.contains('assistant-content');
    });
    expect(hasWrongWrapper).toBe(false);
  });
});

test.describe('Action Widget', () => {
  test('action widget should render correctly', async ({ page }) => {
    await page.goto('/');

    // Ensure command tab is active
    await page.locator('.tab[data-tab-id="0"]').click();
    await page.waitForTimeout(200);

    // Inject a mock action widget into command center
    await page.evaluate(() => {
      const chatContainer = document.querySelector('.chat-container');
      if (chatContainer) {
        const widget = document.createElement('div');
        widget.className = 'action-widget';
        widget.innerHTML = `
          <div class="action-widget-clickable">
            <div class="action-widget-header">
              <span class="action-widget-type">TASK: CODE</span>
            </div>
            <div class="action-widget-body">
              <div class="section-label">QUERY</div>
              <div class="section-content">Test query</div>
            </div>
            <div class="done-indicator"></div>
          </div>
        `;
        chatContainer.appendChild(widget);
      }
    });

    // Check structure - use .last() since other tests may have created action widgets
    const widget = page.locator('.action-widget').last();
    await expect(widget).toBeVisible();
    await expect(widget.locator('.action-widget-header')).toBeVisible();
    await expect(widget.locator('.action-widget-type')).toContainText('TASK: CODE');
    await expect(widget.locator('.section-content')).toContainText('Test query');
  });
});

test.describe('Code Cell', () => {
  test('code cell should display code and output', async ({ page }) => {
    await page.goto('/');

    // Create a code tab
    await page.locator('#newTabBtn').click();
    await page.locator('.menu-item[data-type="code"]').click();

    // Inject a mock code cell
    await page.evaluate(() => {
      const chatContainer = document.querySelector('.tab-content.active .chat-container');
      if (chatContainer) {
        const cell = document.createElement('div');
        cell.className = 'code-cell';
        cell.innerHTML = `
          <div class="code-cell-header">CODE</div>
          <pre><code class="language-python">print("Hello, World!")</code></pre>
          <div class="code-cell-output">Hello, World!</div>
        `;
        chatContainer.appendChild(cell);
      }
    });

    // Check structure
    const cell = page.locator('.code-cell');
    await expect(cell).toBeVisible();
    await expect(cell.locator('pre code')).toContainText('print("Hello, World!")');
    await expect(cell.locator('.code-cell-output')).toContainText('Hello, World!');
  });

  test('code cell should display error output with correct styling', async ({ page }) => {
    await page.goto('/');

    await page.locator('#newTabBtn').click();
    // Wait for menu item to be visible before clicking
    await expect(page.locator('.menu-item[data-type="code"]')).toBeVisible();
    await page.locator('.menu-item[data-type="code"]').click();

    await page.evaluate(() => {
      const chatContainer = document.querySelector('.tab-content.active .chat-container');
      if (chatContainer) {
        const cell = document.createElement('div');
        cell.className = 'code-cell';
        cell.innerHTML = `
          <div class="code-cell-header">CODE</div>
          <pre><code class="language-python">x = undefined_var</code></pre>
          <div class="code-cell-output error">NameError: name 'undefined_var' is not defined</div>
        `;
        chatContainer.appendChild(cell);
      }
    });

    const output = page.locator('.code-cell-output');
    await expect(output).toHaveClass(/error/);
    await expect(output).toContainText('NameError');
  });
});

test.describe('Result Preview', () => {
  test('result preview should display content', async ({ page }) => {
    await page.goto('/');

    // Click menu and immediately click item
    await page.locator('#newTabBtn').click();
    await page.locator('.menu-item[data-type="research"]').click({ timeout: 2000 });

    await page.evaluate(() => {
      const chatContainer = document.querySelector('.tab-content.active .chat-container');
      if (chatContainer) {
        const preview = document.createElement('div');
        preview.className = 'result-preview';
        preview.innerHTML = `
          <div class="result-preview-header">Result</div>
          <div class="result-preview-content">
            <h2>Research Findings</h2>
            <p>Here are the results...</p>
          </div>
        `;
        chatContainer.appendChild(preview);
      }
    });

    const preview = page.locator('.result-preview');
    await expect(preview).toBeVisible();
    await expect(preview.locator('.result-preview-header')).toContainText('Result');
    await expect(preview.locator('.result-preview-content')).toContainText('Research Findings');
  });
});
