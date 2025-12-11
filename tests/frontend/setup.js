/**
 * Test setup file - runs before each test file
 * Sets up DOM environment and global mocks
 */

// Mock localStorage
const localStorageMock = {
  getItem: vi.fn(),
  setItem: vi.fn(),
  removeItem: vi.fn(),
  clear: vi.fn(),
};
global.localStorage = localStorageMock;

// Mock fetch
global.fetch = vi.fn();

// Mock Prism (syntax highlighter)
global.Prism = {
  highlightElement: vi.fn(),
  highlightAll: vi.fn(),
};

// Reset mocks before each test
beforeEach(() => {
  vi.clearAllMocks();
  document.body.innerHTML = '';
});
