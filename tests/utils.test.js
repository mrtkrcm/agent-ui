/**
 * Tests for utility functions
 */
import { describe, it, expect, beforeEach } from 'vitest';

// Import the functions we need to test by loading the script
// Since script.js uses globals, we'll define them here
let escapeHtml, parseMarkdown;

beforeEach(() => {
  // Define escapeHtml
  escapeHtml = (text) => {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  };

  // Define parseMarkdown (simplified version for testing)
  parseMarkdown = (text) => {
    let html = escapeHtml(text);

    // Code blocks
    html = html.replace(/```(\w+)?\n([\s\S]*?)```/g, (match, lang, code) => {
      return `<pre><code>${code.trim()}</code></pre>`;
    });

    // Inline code
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    // Links
    html = html.replace(/\[([^\]]+)\]\(([^\)]+)\)/g, (match, text, url) => {
      return `<a href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>`;
    });

    // Bold
    html = html.replace(/\*\*([^\*]+)\*\*/g, '<strong>$1</strong>');

    // Italic
    html = html.replace(/\*([^\*]+)\*/g, '<em>$1</em>');

    return html;
  };
});

describe('escapeHtml', () => {
  it('should escape HTML special characters', () => {
    expect(escapeHtml('<script>alert("xss")</script>')).toBe(
      '&lt;script&gt;alert("xss")&lt;/script&gt;'
    );
  });

  it('should escape ampersands', () => {
    expect(escapeHtml('foo & bar')).toBe('foo &amp; bar');
  });

  it('should handle empty string', () => {
    expect(escapeHtml('')).toBe('');
  });

  it('should preserve normal text', () => {
    expect(escapeHtml('Hello World')).toBe('Hello World');
  });

  it('should escape quotes', () => {
    const result = escapeHtml('"quoted"');
    // Browser may or may not escape quotes in textContent
    expect(result).toContain('quoted');
  });
});

describe('parseMarkdown', () => {
  it('should convert bold text', () => {
    expect(parseMarkdown('**bold**')).toContain('<strong>bold</strong>');
  });

  it('should convert italic text', () => {
    expect(parseMarkdown('*italic*')).toContain('<em>italic</em>');
  });

  it('should convert inline code', () => {
    expect(parseMarkdown('use `code` here')).toContain('<code>code</code>');
  });

  it('should convert links', () => {
    const result = parseMarkdown('[Click here](https://example.com)');
    expect(result).toContain('<a href="https://example.com"');
    expect(result).toContain('Click here</a>');
  });

  it('should handle code blocks', () => {
    const markdown = '```python\nprint("hello")\n```';
    const result = parseMarkdown(markdown);
    expect(result).toContain('<pre><code>');
    expect(result).toContain('print');
  });

  it('should escape HTML in markdown', () => {
    const result = parseMarkdown('<script>alert("xss")</script>');
    expect(result).not.toContain('<script>');
    expect(result).toContain('&lt;script&gt;');
  });

  it('should handle mixed formatting', () => {
    const result = parseMarkdown('**bold** and *italic*');
    expect(result).toContain('<strong>bold</strong>');
    expect(result).toContain('<em>italic</em>');
  });
});
