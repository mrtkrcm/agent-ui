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
    },
    {
        "type": "function",
        "function": {
            "name": "upload_files",
            "description": "Upload files from the local workspace to the code execution environment for analysis. Files will be available at /home/user/<filename>. Use this to load data files, scripts, or any files you need to analyze.",
            "parameters": {
                "type": "object",
                "properties": {
                    "paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of file paths relative to the workspace root (e.g., ['data/sales.csv', 'config.json'])"
                    }
                },
                "required": ["paths"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "download_files",
            "description": "Download files from the code execution environment to the local workspace. Use this to save generated files, processed data, or any output files you want to keep.",
            "parameters": {
                "type": "object",
                "properties": {
                    "files": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "sandbox_path": {
                                    "type": "string",
                                    "description": "Path in the sandbox (e.g., '/home/user/output.csv')"
                                },
                                "local_path": {
                                    "type": "string",
                                    "description": "Destination path relative to workspace (e.g., 'results/output.csv')"
                                }
                            },
                            "required": ["sandbox_path", "local_path"]
                        },
                        "description": "List of files to download with their sandbox and local paths"
                    }
                },
                "required": ["files"]
            }
        }
    }
]

MAX_TURNS = 40
MAX_RETRIES = 3  # Maximum retries for LLM calls
RETRY_DELAYS = [2, 5, 10]  # Delay in seconds for each retry attempt


def parse_llm_error(error: Exception) -> dict:
    """Parse LLM error to extract useful message for frontend"""
    error_str = str(error)

    # Try to extract JSON error message
    try:
        json_match = re.search(r'\{.*\}', error_str)
        if json_match:
            error_data = json.loads(json_match.group())
            return {
                "message": error_data.get("message", error_str),
                "type": error_data.get("type", "unknown_error"),
                "code": error_data.get("code", "unknown"),
                "retryable": error_data.get("type") == "too_many_requests_error" or "429" in error_str
            }
    except:
        pass

    # Check for common retryable errors
    retryable = any(x in error_str.lower() for x in ["429", "rate limit", "too many requests", "overloaded", "high traffic"])

    return {
        "message": error_str,
        "type": "unknown_error",
        "code": "unknown",
        "retryable": retryable
    }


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


def upload_files_to_sandbox(sbx: Sandbox, paths: List[str], files_root: str) -> str:
    """
    Upload multiple files to the sandbox.

    Args:
        sbx: E2B sandbox instance
        paths: List of relative file paths
        files_root: Root directory to resolve relative paths

    Returns:
        String describing what was uploaded or errors encountered
    """
    results = []

    for rel_path in paths:
        # Normalize the path (remove ./ prefix if present)
        rel_path = rel_path.lstrip('./')
        local_path = os.path.join(files_root, rel_path)

        # Security check: ensure path doesn't escape files_root
        real_local = os.path.realpath(local_path)
        real_root = os.path.realpath(files_root)
        if not real_local.startswith(real_root):
            results.append(f"Error: {rel_path} - path outside workspace")
            continue

        if not os.path.exists(local_path):
            results.append(f"Error: {rel_path} - file not found")
            continue

        if not os.path.isfile(local_path):
            results.append(f"Error: {rel_path} - not a file")
            continue

        try:
            # Get just the filename for the sandbox path
            filename = os.path.basename(rel_path)
            sandbox_path = f"/home/user/{filename}"

            with open(local_path, "rb") as f:
                sbx.files.write(sandbox_path, f)

            results.append(f"Uploaded: {rel_path} -> {sandbox_path}")
        except Exception as e:
            results.append(f"Error uploading {rel_path}: {str(e)}")

    return "\n".join(results)


def download_files_from_sandbox(sbx: Sandbox, files: List[Dict], files_root: str) -> str:
    """
    Download multiple files from the sandbox to the local workspace.

    Args:
        sbx: E2B sandbox instance
        files: List of dicts with 'sandbox_path' and 'local_path' keys
        files_root: Root directory to resolve relative paths

    Returns:
        String describing what was downloaded or errors encountered
    """
    results = []

    for file_spec in files:
        sandbox_path = file_spec.get('sandbox_path', '')
        local_rel_path = file_spec.get('local_path', '')

        if not sandbox_path or not local_rel_path:
            results.append(f"Error: Missing sandbox_path or local_path")
            continue

        # Normalize the local path (remove ./ prefix if present)
        local_rel_path = local_rel_path.lstrip('./')
        local_path = os.path.join(files_root, local_rel_path)

        # Security check: ensure path doesn't escape files_root
        real_local = os.path.realpath(os.path.dirname(local_path))
        real_root = os.path.realpath(files_root)
        # Need to handle case where parent dir doesn't exist yet
        test_path = local_path
        while not os.path.exists(os.path.dirname(test_path)):
            test_path = os.path.dirname(test_path)
        real_local = os.path.realpath(test_path)
        if not real_local.startswith(real_root):
            results.append(f"Error: {local_rel_path} - path outside workspace")
            continue

        try:
            # Read file content from sandbox
            content = sbx.files.read(sandbox_path)

            # Create parent directories if needed
            os.makedirs(os.path.dirname(local_path), exist_ok=True)

            # Write to local file
            # Content from e2b can be bytes or string
            mode = 'wb' if isinstance(content, bytes) else 'w'
            with open(local_path, mode) as f:
                f.write(content)

            results.append(f"Downloaded: {sandbox_path} -> {local_rel_path}")
        except Exception as e:
            results.append(f"Error downloading {sandbox_path}: {str(e)}")

    return "\n".join(results)


def stream_code_execution(client, model: str, messages: List[Dict], sbx: Sandbox, files_root: str = None):
    """
    Stream code execution results

    Yields:
        dict: Updates with type 'thinking', 'code', or 'done'

    Args:
        client: OpenAI-compatible client
        model: Model name to use
        messages: Conversation messages
        sbx: E2B sandbox instance
        files_root: Root directory for file uploads (optional)
    """
    turns = 0
    done = False
    figure_counter = 0  # Track figure numbers
    figure_data = {}  # Store figure data by name for result rendering

    while not done and turns < MAX_TURNS:
        turns += 1

        # Retry loop for LLM calls
        response = None
        last_error = None

        for attempt in range(MAX_RETRIES):
            try:
                # Call LLM with tools
                response = client.chat.completions.create(
                    messages=messages,
                    model=model,
                    tools=TOOLS,
                    tool_choice="auto",
                )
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
                    except json.JSONDecodeError as e:
                        error_msg = f"JSON parse error: {e}. Raw arguments: {tool_call.function.arguments[:500]}"
                        print(f"[code.py] {error_msg}")
                        # Treat as tool error so LLM can recover
                        output = f"Error parsing code arguments: {e}"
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
                        yield {"type": "error", "content": f"Failed to parse code arguments: {e}"}
                        continue
                    except KeyError as e:
                        error_msg = f"Missing required key {e} in arguments: {tool_call.function.arguments[:500]}"
                        print(f"[code.py] {error_msg}")
                        output = f"Error: Missing required 'code' parameter"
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
                        yield {"type": "error", "content": output}
                        continue

                    # Send code cell (before execution)
                    yield {"type": "code_start", "code": code}

                    # Execute code
                    try:
                        execution = sbx.run_code(code)
                        output = parse_execution_result(execution)
                        has_error = execution.error is not None

                        # Debug logging for E2B execution results
                        print(f"[E2B DEBUG] Number of results: {len(execution.results)}")
                        for i, result in enumerate(execution.results):
                            print(f"[E2B DEBUG] Result {i}:")
                            print(f"  - text: {result.text[:100] if result.text else None}...")
                            print(f"  - png: {len(result.png) if result.png else None} bytes")
                            print(f"  - jpeg: {len(result.jpeg) if result.jpeg else None} bytes")
                            print(f"  - svg: {len(result.svg) if result.svg else None} bytes")
                            print(f"  - all attrs: {[a for a in dir(result) if not a.startswith('_')]}")

                        # Extract images and assign figure names
                        images = []
                        figure_names = []

                        for result in execution.results:
                            if not (result.png or result.jpeg or result.svg):
                                continue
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

                elif tool_call.function.name == "upload_files":
                    # Parse arguments
                    try:
                        args = json.loads(tool_call.function.arguments)
                        paths = args["paths"]
                    except (json.JSONDecodeError, KeyError) as e:
                        error_msg = f"Failed to parse upload_files arguments: {e}. Raw: {tool_call.function.arguments[:500]}"
                        print(f"[code.py] {error_msg}")
                        output = f"Error parsing upload_files arguments: {e}"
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
                        yield {"type": "error", "content": output}
                        continue

                    # Check if files_root is available
                    if not files_root:
                        output = "Error: File upload not available - no workspace configured"
                    else:
                        # Upload files
                        output = upload_files_to_sandbox(sbx, paths, files_root)

                    # Send upload notification to UI
                    yield {"type": "upload", "paths": paths, "output": output}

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

                elif tool_call.function.name == "download_files":
                    # Parse arguments
                    try:
                        args = json.loads(tool_call.function.arguments)
                        files = args["files"]
                    except (json.JSONDecodeError, KeyError) as e:
                        error_msg = f"Failed to parse download_files arguments: {e}. Raw: {tool_call.function.arguments[:500]}"
                        print(f"[code.py] {error_msg}")
                        output = f"Error parsing download_files arguments: {e}"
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
                        yield {"type": "error", "content": output}
                        continue

                    # Check if files_root is available
                    if not files_root:
                        output = "Error: File download not available - no workspace configured"
                    else:
                        # Download files
                        output = download_files_from_sandbox(sbx, files, files_root)

                    # Extract paths for UI display
                    paths = [f"{f.get('sandbox_path', '')} -> {f.get('local_path', '')}" for f in files]

                    # Send download notification to UI
                    yield {"type": "download", "paths": paths, "output": output}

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
