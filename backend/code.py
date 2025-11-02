"""
Code notebook backend - handles code execution with E2B
"""
import json
import os
import re
from typing import List, Dict, Optional
from e2b_code_interpreter import Sandbox


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "execute_code",
            "description": "Execute Python code in a stateful environment. Variables and imports persist between executions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {
                        "type": "string",
                        "description": "The Python code to execute."
                    }
                },
                "required": ["code"]
            }
        }
    }
]

MAX_TURNS = 40


def parse_execution_result(execution, max_output_length=1000):
    """Parse execution result for LLM feedback"""
    output = []

    def truncate_if_needed(text):
        if len(text) > max_output_length:
            return text[:max_output_length] + f"\n[Output truncated - {len(text)} chars total]"
        return text

    # Check for images/plots
    has_images = any(result.png or result.jpeg or result.svg for result in execution.results)

    if has_images:
        output.append("[Plot/Image generated]")

    if execution.results:
        # Filter out Figure text representations
        text_results = [result.text for result in execution.results if result.text and not result.text.startswith('<Figure')]
        if text_results:
            output.append(truncate_if_needed("\n".join(text_results)))

    if execution.logs.stdout:
        output.append(truncate_if_needed("\n".join(execution.logs.stdout)))
    if execution.logs.stderr:
        output.append(truncate_if_needed("\n".join(execution.logs.stderr)))
    if execution.error is not None:
        output.append(truncate_if_needed(execution.error.traceback))

    return "\n".join(filter(None, output))


def format_code_cell(code: str, execution_result: str = None, error: bool = False, images: list = None):
    """Format a code cell for display in the UI"""
    return {
        "type": "code",
        "code": code,
        "output": execution_result,
        "error": error,
        "images": images or []
    }


def format_thinking_cell(content: str):
    """Format assistant thinking for display"""
    return {
        "type": "thinking",
        "content": content
    }


def stream_code_execution(client, model: str, messages: List[Dict], sbx: Sandbox):
    """
    Stream code execution results

    Yields:
        dict: Updates with type 'thinking', 'code', or 'done'
    """
    turns = 0
    done = False
    figure_counter = 0  # Track figure numbers
    figure_data = {}  # Store figure data by name for result rendering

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

        # Check for result tags
        result_match = re.search(r'<result>(.*?)</result>', content, re.DOTALL | re.IGNORECASE)
        result_content = None
        thinking_content = content

        if result_match:
            print("RESULT:", content)
            result_content = result_match.group(1).strip()
            # Remove result tags from thinking display
            thinking_content = re.sub(r'<result>.*?</result>', '', content, flags=re.DOTALL | re.IGNORECASE).strip()

        # Send thinking if there's content (excluding result tags)
        if thinking_content.strip():
            yield format_thinking_cell(thinking_content)

        # Send result as a special highlighted message in the CODE notebook
        if result_content:
            yield {"type": "result_preview", "content": result_content, "figures": figure_data}

        # Handle tool calls
        if tool_calls:
            for tool_call in tool_calls:
                if tool_call.function.name == "execute_code":
                    # Parse arguments
                    try:
                        args = json.loads(tool_call.function.arguments)
                        code = args["code"]
                    except:
                        yield {"type": "error", "content": "Failed to parse code arguments"}
                        return

                    # Send code cell (before execution)
                    yield {"type": "code_start", "code": code}

                    # Execute code
                    try:
                        execution = sbx.run_code(code)
                        output = parse_execution_result(execution)
                        has_error = execution.error is not None

                        # Extract images and assign figure names
                        images = []
                        figure_names = []
                        for result in execution.results:
                            if result.png or result.jpeg or result.svg:
                                figure_counter += 1
                                figure_name = f"figure_{figure_counter}"
                                figure_names.append(figure_name)

                                if result.png:
                                    images.append({"type": "png", "data": result.png, "name": figure_name})
                                    figure_data[figure_name] = {"type": "png", "data": result.png}
                                elif result.jpeg:
                                    images.append({"type": "jpeg", "data": result.jpeg, "name": figure_name})
                                    figure_data[figure_name] = {"type": "jpeg", "data": result.jpeg}
                                elif result.svg:
                                    images.append({"type": "svg", "data": result.svg, "name": figure_name})
                                    figure_data[figure_name] = {"type": "svg", "data": result.svg}

                        # Add figure info to output for LLM
                        if figure_names:
                            figure_info = f"\n[Generated figures: {', '.join(figure_names)}]"
                            output = (output + figure_info) if output else figure_info.strip()

                        # Send execution result
                        yield format_code_cell(code, output, has_error, images)

                    except Exception as e:
                        error_str = str(e)
                        # Check if this is a sandbox timeout error - if so, re-raise to trigger cleanup
                        if "502" in error_str or "sandbox was not found" in error_str.lower() or "timeout" in error_str.lower():
                            raise  # Re-raise to be caught by main.py handler

                        yield format_code_cell(code, f"Execution error: {str(e)}", True)
                        output = f"Execution failed: {str(e)}"
                        has_error = True

                    # Add to message history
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
                        "content": output
                    })
        else:
            # No tool calls - we're done
            messages.append({"role": "assistant", "content": content})
            done = True

        # If we found a result tag, send it with figure data
        if result_content:
            yield {"type": "result", "content": result_content, "figures": figure_data}

        # Yield generating state between turns
        if not done:
            yield {"type": "generating"}

    # Send done signal
    yield {"type": "done"}
