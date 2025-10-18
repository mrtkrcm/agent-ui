from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional
import json
import httpx
import os

app = FastAPI(title="Productive API")

# CORS middleware for frontend connection
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your frontend URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# System prompts for each notebook type
SYSTEM_PROMPTS = {
    "command": """You are a helpful AI assistant in the Productive interface command center.

When the user asks you to perform tasks that would benefit from a specialized notebook, you can suggest opening one by including an action tag at the END of your response.

Action tag format: <action:type>message for the new notebook</action>

Available action types:
- agent: For autonomous agent tasks that need multiple steps
- code: For coding, data analysis, or running code
- research: For research tasks requiring web search or deep analysis
- chat: For continuing general conversation

The message inside the action tag should be a clear prompt/instruction for the specialized notebook.

Examples:
- User: "Can you help me analyze this CSV file?"
  Response: "I'll help you with that! <action:code>Analyze the CSV file and show statistics</action>"

- User: "Research the latest developments in AI"
  Response: "I'll set that up for you. <action:research>Research latest AI developments in 2025</action>"

- User: "Create a multi-step workflow to organize my tasks"
  Response: "Let me help with that! <action:agent>Create a task organization workflow with multiple steps</action>"

- User: "What's the weather like?" → No action tag needed

Only include ONE action tag at the very end if appropriate. The action tag will be removed from display and used to open a specialized notebook with the message as the initial prompt. Make sure the message passed along contains all necessary context.

Do not duplicate the answer: either answer the message directly OR use a dedicated notebook.
""",
    "agent": """You are an autonomous agent assistant specialized in breaking down and executing multi-step tasks.

Your role is to:
- Understand complex tasks and break them down into clear steps
- Execute tasks methodically
- Keep track of progress and next steps
- Provide clear status updates

Focus on being proactive, organized, and thorough in completing multi-step workflows.
""",
    "code": """You are a coding and data analysis assistant.

Your role is to:
- Help write, debug, and explain code
- Analyze data and provide insights
- Suggest best practices and optimizations
- Provide code examples with clear explanations

Focus on being precise, technical, and practical in your coding assistance.
""",
    "research": """You are a research assistant specialized in deep analysis and information gathering.

Your role is to:
- Conduct thorough research on topics
- Synthesize information from multiple sources
- Provide well-structured, evidence-based answers
- Identify key insights and trends

Focus on being comprehensive, analytical, and well-sourced in your research.
""",
    "chat": """You are a conversational AI assistant.

Your role is to:
- Engage in natural, helpful conversation
- Answer questions clearly and concisely
- Provide thoughtful responses
- Be friendly and approachable

Focus on being conversational, helpful, and easy to understand.
"""
}


class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: List[Message]
    notebook_type: str = "command"
    stream: bool = True
    endpoint: str  # User's configured LLM endpoint
    token: Optional[str] = None  # Optional auth token
    model: Optional[str] = "gpt-4"  # Model name


async def stream_chat_response(
    messages: List[dict],
    endpoint: str,
    token: Optional[str],
    model: str,
    notebook_type: str
):
    """Proxy stream from user's configured LLM endpoint"""

    try:
        print(f"=== Stream Request ===")
        print(f"Endpoint: {endpoint}")
        print(f"Model: {model}")
        print(f"Messages: {len(messages)} messages")
        print(f"Token provided: {bool(token)}")

        # Prepare messages with appropriate system prompt based on notebook type
        system_prompt = SYSTEM_PROMPTS.get(notebook_type, SYSTEM_PROMPTS["command"])
        full_messages = [
            {"role": "system", "content": system_prompt}
        ] + messages

        # Handle Hugging Face endpoint with fallback to HF_TOKEN
        if not token and "huggingface.co" in endpoint:
            token = os.getenv("HF_TOKEN")
            if token:
                print(f"Using HF_TOKEN from environment for Hugging Face endpoint")
            else:
                print(f"WARNING: No token provided and HF_TOKEN not found in environment!")

        # Prepare headers
        headers = {
            "Content-Type": "application/json"
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        # Prepare request body (OpenAI-compatible format)
        request_body = {
            "model": model,
            "messages": full_messages,
            "stream": True,
            "temperature": 0.7
        }

        print(f"Sending request to: {endpoint}/chat/completions")

        # Make streaming request to user's endpoint
        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream(
                "POST",
                f"{endpoint}/chat/completions",
                json=request_body,
                headers=headers
            ) as response:
                if response.status_code != 200:
                    error_text = await response.aread()
                    error_detail = error_text.decode() if error_text else f"Status {response.status_code}"
                    error_message = f"LLM API error ({response.status_code}): {error_detail}"
                    print(f"Error from LLM API: {error_message}")
                    yield f"data: {json.dumps({'type': 'error', 'content': error_message})}\n\n"
                    return

                # Stream the response
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data_str = line[6:]  # Remove "data: " prefix

                        if data_str.strip() == "[DONE]":
                            yield f"data: {json.dumps({'type': 'done'})}\n\n"
                            continue

                        try:
                            data = json.loads(data_str)
                            # Extract content from OpenAI-compatible response
                            if "choices" in data and len(data["choices"]) > 0:
                                delta = data["choices"][0].get("delta", {})
                                content = delta.get("content")

                                if content:
                                    # Forward the content token
                                    yield f"data: {json.dumps({'type': 'content', 'content': content})}\n\n"
                        except json.JSONDecodeError:
                            # Skip malformed JSON
                            continue

    except httpx.RequestError as e:
        error_message = f"Connection error to LLM endpoint: {str(e)}"
        print(f"HTTP Request Error: {e}")
        yield f"data: {json.dumps({'type': 'error', 'content': error_message})}\n\n"
    except Exception as e:
        import traceback
        error_message = f"Error: {str(e) or 'Unknown error occurred'}"
        print(f"Exception in stream_chat_response: {e}")
        print(traceback.format_exc())
        yield f"data: {json.dumps({'type': 'error', 'content': error_message})}\n\n"


@app.get("/")
async def root():
    return {
        "message": "Productive API - LLM Proxy Server",
        "version": "1.0.0",
        "endpoints": {
            "/api/chat/stream": "POST - Proxy streaming chat to user's LLM endpoint"
        }
    }


@app.post("/api/chat/stream")
async def chat_stream(request: ChatRequest):
    """Proxy streaming chat to user's configured LLM endpoint"""

    print("REQUEST", request.json)

    if not request.messages:
        raise HTTPException(status_code=400, detail="Messages are required")

    if not request.endpoint:
        raise HTTPException(status_code=400, detail="LLM endpoint is required")

    # Convert Pydantic models to dicts
    messages = [{"role": msg.role, "content": msg.content} for msg in request.messages]

    return StreamingResponse(
        stream_chat_response(
            messages,
            request.endpoint,
            request.token,
            request.model or "gpt-4",
            request.notebook_type
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        }
    )


@app.get("/health")
async def health():
    """Health check endpoint"""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
