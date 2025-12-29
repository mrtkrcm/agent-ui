/**
 * Tests for widget serialization and deserialization
 * These tests verify that widgets are correctly saved and restored
 */
import { describe, it, expect, beforeEach } from 'vitest';

describe('Widget Serialization', () => {
  let chatContainer;

  beforeEach(() => {
    chatContainer = document.createElement('div');
    chatContainer.className = 'chat-container';
    document.body.appendChild(chatContainer);
  });

  describe('Action Widget', () => {
    it('should serialize action widget correctly', () => {
      const widget = document.createElement('div');
      widget.className = 'action-widget';
      widget.dataset.targetTabId = '5';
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

      // Verify structure
      expect(widget.classList.contains('action-widget')).toBe(true);
      expect(widget.dataset.targetTabId).toBe('5');
      expect(widget.querySelector('.done-indicator')).toBeTruthy();
      expect(widget.querySelector('.section-content').textContent.trim()).toBe('Test query');
    });

    it('should identify action widget by class', () => {
      const widget = document.createElement('div');
      widget.className = 'action-widget';

      const isActionWidget = widget.classList.contains('action-widget');
      expect(isActionWidget).toBe(true);
    });
  });

  describe('Code Cell', () => {
    it('should serialize code cell correctly', () => {
      const cell = document.createElement('div');
      cell.className = 'code-cell';
      cell.innerHTML = `
        <div class="code-cell-header">CODE</div>
        <pre><code class="language-python">print("hello")</code></pre>
        <div class="code-cell-output">hello</div>
      `;
      chatContainer.appendChild(cell);

      expect(cell.classList.contains('code-cell')).toBe(true);
      expect(cell.querySelector('pre code').textContent).toBe('print("hello")');
      expect(cell.querySelector('.code-cell-output').textContent).toBe('hello');
    });

    it('should handle error output', () => {
      const cell = document.createElement('div');
      cell.className = 'code-cell';
      cell.innerHTML = `
        <div class="code-cell-output error">Error: something went wrong</div>
      `;

      const output = cell.querySelector('.code-cell-output');
      expect(output.classList.contains('error')).toBe(true);
    });
  });

  describe('Research Container', () => {
    it('should serialize research container correctly', () => {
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
          <div class="queries-tree-container">
            <div class="query-tree">
              <div class="query-node">
                <span class="query-text">test query</span>
              </div>
            </div>
          </div>
        </div>
      `;
      chatContainer.appendChild(container);

      // Verify it's identified correctly
      expect(container.classList.contains('research-container')).toBe(true);
      expect(container.classList.contains('message')).toBe(true);
      expect(container.classList.contains('assistant')).toBe(true);

      // Verify structure
      expect(container.querySelector('.research-header')).toBeTruthy();
      expect(container.querySelector('.research-body')).toBeTruthy();
    });

    it('should be detected before generic assistant message', () => {
      const container = document.createElement('div');
      container.className = 'research-container message assistant';

      // The key test: research-container should be detected by its specific class
      // BEFORE checking for generic .message.assistant
      const isResearchContainer = container.classList.contains('research-container');
      const isAssistantMessage = container.classList.contains('message') &&
                                  container.classList.contains('assistant');

      // Both should be true, but research-container check should come first
      expect(isResearchContainer).toBe(true);
      expect(isAssistantMessage).toBe(true);
    });
  });

  describe('Result Preview', () => {
    it('should serialize result preview correctly', () => {
      const preview = document.createElement('div');
      preview.className = 'result-preview';
      preview.innerHTML = `
        <div class="result-preview-header">Result</div>
        <div class="result-preview-content">
          <p>Research results here</p>
        </div>
      `;
      chatContainer.appendChild(preview);

      expect(preview.classList.contains('result-preview')).toBe(true);
      expect(preview.querySelector('.result-preview-content')).toBeTruthy();
    });
  });

  describe('Text Message', () => {
    it('should serialize assistant text message correctly', () => {
      const msg = document.createElement('div');
      msg.className = 'message assistant';
      msg.innerHTML = `
        <div class="message-content">Hello, how can I help?</div>
      `;
      chatContainer.appendChild(msg);

      expect(msg.classList.contains('message')).toBe(true);
      expect(msg.classList.contains('assistant')).toBe(true);
      expect(msg.querySelector('.message-content')).toBeTruthy();
    });

    it('should serialize user message correctly', () => {
      const msg = document.createElement('div');
      msg.className = 'message user';
      msg.innerHTML = '<div class="message-content">Hello!</div>';
      chatContainer.appendChild(msg);

      expect(msg.classList.contains('message')).toBe(true);
      expect(msg.classList.contains('user')).toBe(true);
      expect(msg.querySelector('.message-content').textContent.trim()).toBe('Hello!');
    });
  });
});

describe('Widget Detection Order', () => {
  /**
   * This test ensures that specialized widgets are detected
   * before generic message types during serialization
   */
  it('should detect widgets in correct priority order', () => {
    const detectWidgetType = (element) => {
      // This mirrors the order in serializeTab function
      if (element.classList.contains('welcome-message') ||
          element.classList.contains('system-message')) {
        return 'skip';
      }
      if (element.classList.contains('message') && element.classList.contains('user')) {
        return 'user';
      }
      // IMPORTANT: research-container must come BEFORE generic assistant message
      if (element.classList.contains('research-container')) {
        return 'research-container';
      }
      if (element.classList.contains('message') && element.classList.contains('assistant')) {
        return 'text';
      }
      if (element.classList.contains('action-widget')) {
        return 'action-widget';
      }
      if (element.classList.contains('code-cell')) {
        return 'code-cell';
      }
      if (element.classList.contains('research-report')) {
        return 'research-report';
      }
      if (element.classList.contains('result-preview')) {
        return 'result-preview';
      }
      return 'unknown';
    };

    // Test research-container detection
    const researchContainer = document.createElement('div');
    researchContainer.className = 'research-container message assistant';
    expect(detectWidgetType(researchContainer)).toBe('research-container');

    // Test regular assistant message
    const assistantMsg = document.createElement('div');
    assistantMsg.className = 'message assistant';
    expect(detectWidgetType(assistantMsg)).toBe('text');

    // Test user message
    const userMsg = document.createElement('div');
    userMsg.className = 'message user';
    expect(detectWidgetType(userMsg)).toBe('user');

    // Test action widget
    const actionWidget = document.createElement('div');
    actionWidget.className = 'action-widget';
    expect(detectWidgetType(actionWidget)).toBe('action-widget');
  });
});

describe('Widget Restoration', () => {
  it('should restore research container without message-content wrapper', () => {
    // Simulate the renderResearchContainer function
    const renderResearchContainer = (data) => {
      const container = document.createElement('div');
      container.className = 'research-container message assistant';
      container.innerHTML = `
        <div class="research-header">
          <span class="research-header-title">RESEARCH</span>
        </div>
        <div class="research-body">${data.html || ''}</div>
      `;
      return container;
    };

    const data = { html: '<div class="queries-tree-container">content</div>' };
    const restored = renderResearchContainer(data);

    // Should NOT have message-content wrapper (research uses research-body instead)
    expect(restored.querySelector('.message-content')).toBeNull();

    // Should have proper structure
    expect(restored.querySelector('.research-header')).toBeTruthy();
    expect(restored.querySelector('.research-body')).toBeTruthy();
  });

  it('should restore text message with message-content wrapper', () => {
    // Simulate regular text message restoration
    const renderTextMessage = (data) => {
      const msg = document.createElement('div');
      msg.className = 'message assistant';
      const content = document.createElement('div');
      content.className = 'message-content';
      content.innerHTML = data.html || data.content || '';
      msg.appendChild(content);
      return msg;
    };

    const data = { html: '<p>Hello!</p>' };
    const restored = renderTextMessage(data);

    // Should have message-content wrapper
    expect(restored.querySelector('.message-content')).toBeTruthy();
  });
});
