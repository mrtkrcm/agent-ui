FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY pyproject.toml .
RUN pip install --no-cache-dir .

# Copy application code and default settings
COPY backend/ backend/
COPY frontend/ frontend/
COPY settings.json .

# HF Spaces uses port 7860
EXPOSE 7860

# Run the server
# --config-dir /app to use the bundled settings.json
# --workspace-dir /app/workspace for session storage
CMD ["python", "-m", "backend.main", "--port", "7860", "--no-browser", "--config-dir", "/app", "--workspace-dir", "/app/workspace"]
