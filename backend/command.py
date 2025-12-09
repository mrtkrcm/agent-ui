"""
Command center backend - handles tool-based notebook launching
"""
import json
from typing import List, Dict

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
                    }
                },
                "required": ["task"]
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
                    }
                },
                "required": ["task"]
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
                    }
                },
                "required": ["topic"]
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
                    }
                },
                "required": ["message"]
            }
        }
    }
]

MAX_TURNS = 10  # Limit conversation turns in command center


def stream_command_center(client, model: str, messages: List[Dict]):
    """
    Stream command center responses with notebook launching capabilities

    Yields:
        dict: Updates with type 'thinking', 'launch', 'done', or 'error'
    """
    turns = 0
    done = False

    while not done and turns < MAX_TURNS:
        turns += 1

        try:
            # Call LLM with tools
            response = client.chat.completions.create(
                messages=messages,
                model=model,
                tools=TOOLS,
                tool_choice="auto",
            )
        except Exception as e:
            yield {"type": "error", "content": f"LLM error: {str(e)}"}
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

                    # Send launch action to frontend
                    yield {
                        "type": "launch",
                        "notebook_type": notebook_type,
                        "initial_message": initial_message,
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
