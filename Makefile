.PHONY: install dev clean

# Install all dependencies
install:
	pip install -r backend/requirements.txt

# Run development server
dev:
	cd backend && python main.py

# Clean generated files
clean:
	rm -rf node_modules
	rm -rf .pytest_cache
	rm -rf backend/__pycache__
