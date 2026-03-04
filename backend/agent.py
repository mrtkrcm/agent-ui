"""
Web agent backend - autonomous agent with web tools (search, read, screenshot).

Uses the same tool-calling loop pattern as code.py:
  LLM call → parse tool_calls → execute → update history → repeat
"""
import json
import logging
import re
import time
from typing import List, Dict, Optional

from .tools import (
    web_search, read_url,
    execute_web_search, execute_read_url,
)

logger = logging.getLogger(__name__)

TOOLS = [web_search, read_url]

MAX_TURNS = 20
MAX_RETRIES = 3
RETRY_DELAYS = [2, 5, 10]


def parse_llm_error(error: Exception) -> dict:
    """Parse LLM error to extract useful message for frontend."""
    error_str = str(error)
    try:
        json_match = re.search(r'\{.*\}', error_str)
        if json_match:
            error_data = json.loads(json_match.group())
            return {
                "message": error_data.get("message", error_str),
                "retryable": error_data.get("type") == "too_many_requests_error" or "429" in error_str
            }
    except:
        pass

    retryable = any(x in error_str.lower() for x in ["429", "rate limit", "too many requests", "overloaded"])
    return {"message": error_str, "retryable": retryable}


def execute_tool(tool_name: str, args: dict, serper_key: str) -> dict:
    """
    Execute a tool by name and return result dict.

    Returns:
        dict with keys:
        - "content": str result for the LLM
        - "image": optional base64 PNG (for screenshot_url)
        - "display": dict with display-friendly data for frontend
    """
    if tool_name == "web_search":
        query = args.get("query", "")
        num_results = args.get("num_results", 5)
        result_str = execute_web_search(query, serper_key, num_results)
        return {
            "content": result_str,
            "display": {"type": "search", "query": query, "results": result_str}
        }

    elif tool_name == "read_url":
        url = args.get("url", "")
        chunk = args.get("chunk", 0)
        use_html = args.get("use_html", False)
        content = execute_read_url(url, chunk=chunk, use_html=use_html)
        return {
            "content": content,
            "display": {"type": "page", "url": url, "length": len(content), "markdown": content}
        }

    elif tool_name == "screenshot_url":
        url = args.get("url", "")
        base64_png = execute_screenshot_url(url)
        if base64_png:
            return {
                "content": "Screenshot captured successfully. The image is attached.",
                "image": base64_png,
                "display": {"type": "screenshot", "url": url}
            }
        else:
            return {
                "content": f"Failed to take screenshot of {url}. The page may require JavaScript or be inaccessible.",
                "display": {"type": "screenshot_error", "url": url}
            }

    return {"content": f"Unknown tool: {tool_name}", "display": {"type": "error"}}


def stream_agent_execution(
    client,
    model: str,
    messages: List[Dict],
    serper_key: str,
    extra_params: Optional[Dict] = None,
    abort_event=None
):
    """
    Run the agent tool-calling loop.

    Yields dicts with SSE event types:
      - thinking: { content }
      - content: { content }
      - tool_start: { tool, args }
      - tool_result: { tool, result, image? }
      - result_preview: { content }
      - result: { content }
      - generating: {}
      - retry: { attempt, max_attempts, delay, message }
      - error: { content }
      - done: {}
    """
    turns = 0
    done = False
    has_result = False

    while not done and turns < MAX_TURNS:
        # Check abort before each turn
        if abort_event and abort_event.is_set():
            yield {"type": "aborted"}
            return

        turns += 1

        # --- LLM call with retry ---
        response = None
        last_error = None

        for attempt in range(MAX_RETRIES):
            try:
                call_params = {
                    "messages": messages,
                    "model": model,
                    "tools": TOOLS,
                    "tool_choice": "auto",
                }
                if extra_params:
                    call_params["extra_body"] = extra_params
                response = client.chat.completions.create(**call_params)
                break
            except Exception as e:
                last_error = e
                error_info = parse_llm_error(e)
                if attempt < MAX_RETRIES - 1 and error_info["retryable"]:
                    delay = RETRY_DELAYS[attempt]
                    yield {
                        "type": "retry",
                        "attempt": attempt + 1,
                        "max_attempts": MAX_RETRIES,
                        "delay": delay,
                        "message": error_info["message"],
                    }
                    if abort_event:
                        abort_event.wait(delay)
                        if abort_event.is_set():
                            yield {"type": "aborted"}
                            return
                    else:
                        time.sleep(delay)
                else:
                    yield {"type": "error", "content": error_info["message"]}
                    return

        if response is None:
            yield {"type": "error", "content": f"LLM error after {MAX_RETRIES} attempts: {str(last_error)}"}
            return

        # --- Parse response ---
        assistant_message = response.choices[0].message
        content = assistant_message.content or ""
        tool_calls = assistant_message.tool_calls or []

        # Check for <result> tags
        result_match = re.search(r'<result>(.*?)</result>', content, re.DOTALL | re.IGNORECASE)
        result_content = None
        thinking_content = content

        if result_match:
            result_content = result_match.group(1).strip()
            thinking_content = re.sub(r'<result>.*?</result>', '', content, flags=re.DOTALL | re.IGNORECASE).strip()

        # Send thinking/content
        if thinking_content.strip():
            if tool_calls:
                yield {"type": "thinking", "content": thinking_content}
            else:
                yield {"type": "content", "content": thinking_content}

        # Send result preview
        if result_content:
            yield {"type": "result_preview", "content": result_content}

        # --- Handle tool calls ---
        if tool_calls:
            for tool_call in tool_calls:
                # Check abort between tool calls
                if abort_event and abort_event.is_set():
                    yield {"type": "aborted"}
                    return

                func_name = tool_call.function.name

                # Parse arguments
                try:
                    args = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError as e:
                    output = f"Error parsing arguments: {e}"
                    messages.append({
                        "role": "assistant",
                        "content": content,
                        "tool_calls": [{"id": tool_call.id, "type": "function", "function": {"name": func_name, "arguments": tool_call.function.arguments}}]
                    })
                    messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": output})
                    yield {"type": "error", "content": output}
                    continue

                # Signal tool start (include IDs for history reconstruction)
                yield {
                    "type": "tool_start",
                    "tool": func_name,
                    "args": args,
                    "tool_call_id": tool_call.id,
                    "arguments": tool_call.function.arguments,
                    "thinking": content,
                }

                # Execute tool
                result = execute_tool(func_name, args, serper_key)

                # Build tool response message for LLM
                if result.get("image"):
                    # For screenshots, send image as vision content so LLM can see it
                    tool_response_content = [
                        {"type": "text", "text": result["content"]},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{result['image']}"}}
                    ]
                else:
                    tool_response_content = result["content"]

                tool_response_str = tool_response_content if isinstance(tool_response_content, str) else json.dumps(tool_response_content)

                # Add to message history
                messages.append({
                    "role": "assistant",
                    "content": content,
                    "tool_calls": [{"id": tool_call.id, "type": "function", "function": {"name": func_name, "arguments": tool_call.function.arguments}}]
                })
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_response_str
                })

                # Signal tool result to frontend (include response for history)
                tool_result_event = {
                    "type": "tool_result",
                    "tool": func_name,
                    "tool_call_id": tool_call.id,
                    "result": result.get("display", {}),
                    "response": tool_response_str,
                }
                if result.get("image"):
                    tool_result_event["image"] = result["image"]
                yield tool_result_event

        else:
            # No tool calls — we're done
            messages.append({"role": "assistant", "content": content})
            done = True

        # Send result if found
        if result_content:
            has_result = True
            yield {"type": "result", "content": result_content}

        # Signal between-turn processing
        if not done:
            yield {"type": "generating"}

    # If agent finished without a <result>, nudge it for one
    if not has_result:
        messages.append({
            "role": "user",
            "content": "Please provide your final answer now. Wrap it in <result> tags."
        })
        try:
            call_params = {
                "messages": messages,
                "model": model,
            }
            if extra_params:
                call_params["extra_body"] = extra_params
            response = client.chat.completions.create(**call_params)
            nudge_content = response.choices[0].message.content or ""
            result_match = re.search(r'<result>(.*?)</result>', nudge_content, re.DOTALL | re.IGNORECASE)
            if result_match:
                result_content = result_match.group(1).strip()
                thinking = re.sub(r'<result>.*?</result>', '', nudge_content, flags=re.DOTALL | re.IGNORECASE).strip()
                if thinking:
                    yield {"type": "content", "content": thinking}
                yield {"type": "result_preview", "content": result_content}
                yield {"type": "result", "content": result_content}
            elif nudge_content.strip():
                # No result tags but got content — use it as the result
                yield {"type": "result_preview", "content": nudge_content.strip()}
                yield {"type": "result", "content": nudge_content.strip()}
        except Exception as e:
            logger.warning(f"Result nudge failed: {e}")

    yield {"type": "done"}
