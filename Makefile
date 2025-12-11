.PHONY: install dev test test-backend test-frontend test-e2e test-all clean

# Install all dependencies
install:
	python3 -m venv env312
	./env312/bin/pip install -r backend/requirements.txt
	npm install
	npx playwright install chromium

# Run development server
dev:
	cd backend && ../env312/bin/python main.py

# Run backend tests
test-backend:
	./env312/bin/python -m pytest -v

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
	rm -rf env312
	rm -rf test-results
	rm -rf playwright-report
	rm -rf .pytest_cache
	rm -rf backend/.pytest_cache
	rm -rf backend/__pycache__
	rm -rf tests/backend/__pycache__
