FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY pyproject.toml .
RUN pip install --no-cache-dir .

# Copy application code
COPY backend/ backend/
COPY frontend/ frontend/

# HF Spaces uses port 7860
EXPOSE 7860

# Run the server
# --no-browser since we're in a container
# --workspace-dir /app/workspace for session storage
CMD ["python", "-m", "backend.main", "--port", "7860", "--no-browser", "--workspace-dir", "/app/workspace"]
