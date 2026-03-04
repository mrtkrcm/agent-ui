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
# HF_TOKEN defaults to LLM_API_KEY if not set separately
# --config-dir /app to use the bundled settings.json
# --workspace-dir /app/workspace for session storage
CMD ["sh", "-c", "HF_TOKEN=${HF_TOKEN:-$LLM_API_KEY} exec python -m backend.main --port 7860 --no-browser --config-dir /app --workspace-dir /app/workspace"]
