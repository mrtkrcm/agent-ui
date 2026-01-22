"""
Command center backend - handles tool-based notebook launching
"""
import json
import logging
import os
import re
from typing import List, Dict

logger = logging.getLogger(__name__)

# Tool definitions for launching notebooks
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "launch_agent_notebook",
            "description": "Launch an autonomous agent notebook for multi-step tasks that need planning and execution. Use this for complex workflows, task organization, or anything requiring multiple coordinated steps.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": "The task or instruction for the agent. Should contain all necessary context."
                    },
                    "task_id": {
                        "type": "string",
                        "description": "A 2-3 word summary of the task, separated by dashes."
                    }
                },
                "required": ["task", "task_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "launch_code_notebook",
            "description": "Launch a code notebook with Python execution environment. Use this for data analysis, creating visualizations, running code, debugging, or anything involving programming.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task": {
                        "type": "string",
                        "description": "The coding task or question. Should contain all necessary context."
                    },
                    "task_id": {
                        "type": "string",
                        "description": "A 2-3 word summary of the task, separated by dashes."
                    }
                },
                "required": ["task", "task_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "launch_research_notebook",
            "description": "Launch a research notebook for deep analysis requiring web search. Use this for researching topics, gathering information from multiple sources, or analyzing current information.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {
                        "type": "string",
                        "description": "The research topic or question. Should be clear and specific."
                    },
                    "task_id": {
                        "type": "string",
                        "description": "A 2-3 word summary of the research topic, separated by dashes."
                    }
                },
                "required": ["topic", "task_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "launch_chat_notebook",
            "description": "Launch a conversational chat notebook for extended back-and-forth discussion. Use this when the user wants to continue a conversation in a dedicated space.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {
                        "type": "string",
                        "description": "The initial message or context for the chat."
                    },
                    "task_id": {
                        "type": "string",
                        "description": "A 2-3 word summary of the conversation topic, separated by dashes."
                    }
                },
                "required": ["message", "task_id"]
            }
        }
    }
]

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


def stream_command_center(client, model: str, messages: List[Dict], extra_params: dict = None):
    """
    Stream command center responses with notebook launching capabilities

    Yields:
        dict: Updates with type 'thinking', 'launch', 'done', or 'error'
    """
    turns = 0
    done = False

    while not done and turns < MAX_TURNS:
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

        # Handle tool calls (notebook launches)
        if tool_calls:
            for tool_call in tool_calls:
                function_name = tool_call.function.name

                # Parse arguments
                try:
                    args = json.loads(tool_call.function.arguments)
                except:
                    yield {"type": "error", "content": "Failed to parse tool arguments"}
                    return

                # Map function names to notebook types
                notebook_type_map = {
                    "launch_agent_notebook": "agent",
                    "launch_code_notebook": "code",
                    "launch_research_notebook": "research",
                    "launch_chat_notebook": "chat"
                }

                notebook_type = notebook_type_map.get(function_name)

                if notebook_type:
                    # Get the message/task/topic from args
                    initial_message = args.get("task") or args.get("topic") or args.get("message")
                    task_id = args.get("task_id", "")

                    # Send launch action to frontend
                    yield {
                        "type": "launch",
                        "notebook_type": notebook_type,
                        "initial_message": initial_message,
                        "task_id": task_id,
                        "tool_call_id": tool_call.id
                    }

                    # Add tool call to message history for context
                    # (but we don't continue the conversation after launching)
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
                        "content": f"Launched {notebook_type} notebook with task: {initial_message}"
                    })

                    # Notebook launched - we're done
                    done = True
                else:
                    yield {"type": "error", "content": f"Unknown tool: {function_name}"}
                    return
        else:
            # No tool calls - conversation complete
            messages.append({"role": "assistant", "content": content})
            done = True

    # Send done signal
    yield {"type": "done"}
