.PHONY: install dev test test-backend test-frontend test-e2e test-all clean

# Install all dependencies
install:
	pip install -r backend/requirements.txt
	npm install
	npx playwright install chromium

# Run development server
dev:
	cd backend && python main.py

# Run backend tests
test-backend:
	python -m pytest -c tests/pytest.ini -v

# Run frontend unit tests
test-frontend:
	npm run test

# Run E2E tests
test-e2e:
	npm run test:e2e

# Run all tests
test-all: test-backend test-frontend test-e2e

# Alias for test-all
test: test-all

# Clean generated files
clean:
	rm -rf node_modules
	rm -rf test-results
	rm -rf playwright-report
	rm -rf .pytest_cache
	rm -rf tests/.pytest_cache
	rm -rf backend/__pycache__
	rm -rf tests/backend/__pycache__
