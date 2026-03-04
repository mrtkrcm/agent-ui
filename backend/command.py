"""
Command center backend - handles tool-based agent launching
"""
import json
import logging
import os
import re
from typing import List, Dict

logger = logging.getLogger(__name__)

# Tool definitions derived from agent registry
from .agents import get_tools, get_agent_type_map, get_tool_arg

TOOLS = get_tools()

MAX_TURNS = 10  # Limit conversation turns in command center
MAX_RETRIES = 3  # Maximum retries for LLM calls
RETRY_DELAYS = [2, 5, 10]  # Delay in seconds for each retry attempt


# Set FORCE_RETRY=1 to test retry logic with any error
FORCE_RETRY_FOR_TESTING = os.environ.get("FORCE_RETRY", "0") == "1"
if FORCE_RETRY_FOR_TESTING:
    logger.debug("FORCE_RETRY_FOR_TESTING enabled")


def parse_llm_error(error: Exception) -> dict:
    """Parse LLM error to extract useful message for frontend"""
    error_str = str(error)

    # Try to extract JSON error message
    try:
        # Look for JSON in the error string
        json_match = re.search(r'\{.*\}', error_str)
        if json_match:
            error_data = json.loads(json_match.group())
            retryable = error_data.get("type") == "too_many_requests_error" or "429" in error_str
            return {
                "message": error_data.get("message", error_str),
                "type": error_data.get("type", "unknown_error"),
                "code": error_data.get("code", "unknown"),
                "retryable": retryable or FORCE_RETRY_FOR_TESTING
            }
    except:
        pass

    # Check for common retryable errors
    retryable = any(x in error_str.lower() for x in ["429", "rate limit", "too many requests", "overloaded", "high traffic"])

    return {
        "message": error_str,
        "type": "unknown_error",
        "code": "unknown",
        "retryable": retryable or FORCE_RETRY_FOR_TESTING
    }


def stream_command_center(client, model: str, messages: List[Dict], extra_params: dict = None, abort_event=None):
    """
    Stream command center responses with agent launching capabilities

    Yields:
        dict: Updates with type 'thinking', 'launch', 'done', or 'error'
    """
    turns = 0
    done = False

    while not done and turns < MAX_TURNS:
        # Check abort before each turn
        if abort_event and abort_event.is_set():
            yield {"type": "aborted"}
            return

        turns += 1

        # Retry loop for LLM calls
        response = None
        last_error = None

        for attempt in range(MAX_RETRIES):
            try:
                # Simulate 429 error for testing if FORCE_RETRY is set
                if FORCE_RETRY_FOR_TESTING and attempt < MAX_RETRIES - 1:
                    raise Exception("Error code: 429 - {'message': \"We're experiencing high traffic right now! Please try again soon.\", 'type': 'too_many_requests_error', 'param': 'queue', 'code': 'queue_exceeded'}")

                # Call LLM with tools
                call_params = {
                    "messages": messages,
                    "model": model,
                    "tools": TOOLS,
                    "tool_choice": "auto",
                }
                if extra_params:
                    call_params["extra_body"] = extra_params
                response = client.chat.completions.create(**call_params)
                break  # Success, exit retry loop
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
                        "error_type": error_info["type"]
                    }
                    import time
                    if abort_event:
                        abort_event.wait(delay)
                        if abort_event.is_set():
                            yield {"type": "aborted"}
                            return
                    else:
                        time.sleep(delay)
                else:
                    # Final attempt failed or non-retryable error
                    yield {"type": "error", "content": error_info["message"]}
                    return

        if response is None:
            yield {"type": "error", "content": f"LLM error after {MAX_RETRIES} attempts: {str(last_error)}"}
            return

        # Get response
        assistant_message = response.choices[0].message
        content = assistant_message.content or ""
        tool_calls = assistant_message.tool_calls or []

        # Send thinking content if present
        if content.strip():
            yield {"type": "thinking", "content": content}

        # Handle tool calls (agent launches)
        if tool_calls:
            for tool_call in tool_calls:
                # Check abort between tool calls
                if abort_event and abort_event.is_set():
                    yield {"type": "aborted"}
                    return

                function_name = tool_call.function.name

                # Parse arguments
                try:
                    args = json.loads(tool_call.function.arguments)
                except:
                    yield {"type": "error", "content": "Failed to parse tool arguments"}
                    return

                # Map function names to agent types (derived from registry)
                agent_type_map = get_agent_type_map()
                agent_type = agent_type_map.get(function_name)

                if agent_type:
                    # Get the initial message using the registered arg name for this type
                    initial_message = args.get(get_tool_arg(agent_type)) or args.get("task") or args.get("message")
                    task_id = args.get("task_id", "")

                    # Send launch action to frontend
                    yield {
                        "type": "launch",
                        "agent_type": agent_type,
                        "initial_message": initial_message,
                        "task_id": task_id,
                        "tool_call_id": tool_call.id
                    }

                    # Add tool call to message history for context
                    messages.append({
                        "role": "assistant",
                        "content": content,
                        "tool_calls": [{
                            "id": tool_call.id,
                            "type": "function",
                            "function": {
                                "name": tool_call.function.name,
                                "arguments": tool_call.function.arguments,
                            }
                        }]
                    })

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": f"Launched {agent_type} agent with task: {initial_message}"
                    })

                else:
                    yield {"type": "error", "content": f"Unknown tool: {function_name}"}
                    return
            # All agent launches processed — stop and let agents run
            done = True
        else:
            # No tool calls - conversation complete
            messages.append({"role": "assistant", "content": content})
            done = True

    # Send done signal
    yield {"type": "done"}
