# Productive Backend

Minimal FastAPI backend for Productive with streaming support and action tokens.

## Features

- **Streaming responses**: Tokens streamed in real-time via Server-Sent Events (SSE)
- **OpenAI-compatible**: Works with any OpenAI API-compatible endpoint
- **Action tokens**: LLM can suggest opening specialized notebooks via `[ACTION:TYPE]` tokens
- **CORS enabled**: Ready for frontend connection

## Setup

1. **Install dependencies**:
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. **Configure environment**:
   ```bash
   cp .env.example .env
   ```

   Edit `.env` and set your API credentials:
   ```
   OPENAI_API_KEY=your_api_key_here
   OPENAI_BASE_URL=https://api.openai.com/v1
   MODEL_NAME=gpt-4
   ```

   For other OpenAI-compatible providers (Anthropic via proxy, local models, etc.):
   ```
   OPENAI_BASE_URL=http://localhost:11434/v1  # Example: Ollama
   MODEL_NAME=llama2
   ```

3. **Run the server**:
   ```bash
   python main.py
   ```

   Or with uvicorn directly:
   ```bash
   uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```

4. **Update frontend settings**:
   - Open the frontend in browser
   - Click SETTINGS
   - Set endpoint to: `http://localhost:8000/api`
   - Save

## API Endpoints

### `POST /api/chat/stream`

Stream chat responses with optional action tokens.

**Request**:
```json
{
  "messages": [
    {"role": "user", "content": "Help me analyze data"}
  ],
  "notebook_type": "command",
  "stream": true
}
```

**Response**: Server-Sent Events stream
```
data: {"type": "content", "content": "I"}
data: {"type": "content", "content": " can"}
data: {"type": "content", "content": " help"}
...
data: {"type": "done"}
```

### Action Tokens

The LLM can suggest opening specialized notebooks by including action tokens:

- `[ACTION:AGENT]` - Open Agent notebook for multi-step tasks
- `[ACTION:CODE]` - Open Code notebook for data analysis/coding
- `[ACTION:RESEARCH]` - Open Research notebook for research tasks
- `[ACTION:CHAT]` - Open Chat notebook for continued conversation

The frontend automatically:
1. Detects action tokens in the response
2. Removes them from display
3. Opens the appropriate notebook

### `GET /health`

Health check endpoint.

## Architecture

```
Frontend (JavaScript/SSE)
    ↓
FastAPI (streaming endpoint)
    ↓
OpenAI API (or compatible)
```

## Testing

Test the endpoint directly:
```bash
curl -X POST http://localhost:8000/api/chat/stream \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [{"role": "user", "content": "Hello"}],
    "notebook_type": "command"
  }'
```

## Troubleshooting

**"Connection error" in frontend**:
- Check backend is running: `http://localhost:8000`
- Verify endpoint in frontend settings
- Check browser console for CORS errors

**No streaming**:
- Ensure `stream: true` in request
- Check OpenAI API key is valid
- Verify model name is correct

**Action tokens not working**:
- Check LLM response includes `[ACTION:TYPE]` format
- View browser console for detection logs
