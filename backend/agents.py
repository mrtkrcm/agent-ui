"""
Centralized Agent Type Registry.

Adding a new agent type:
  1. Add an entry to AGENT_REGISTRY below
  2. Implement its streaming handler (or use "builtin:chat" for simple LLM proxy)
  The frontend fetches the registry from GET /api/agents at startup — no JS changes needed.

SSE Event Protocol — every handler emits `data: {JSON}\\n\\n` lines with a `type` field.

Required events (all agents):
  - done          : stream complete
  - error         : { content: str } error message

Common optional events:
  - thinking      : { content: str } reasoning text
  - content       : { content: str } streamed response tokens
  - result_preview: { content: str, figures: dict } inline result with optional images
  - result        : { content: str, figures: dict } final output for command center widget
  - generating    : still working between turns
  - retry         : { attempt, max_attempts, delay, message } retrying after error

Code-specific events:
  - code_start    : { code: str } before code execution
  - code          : { output, error, images } code cell result
  - upload        : { paths, output } files uploaded to sandbox
  - download      : { paths, output } files downloaded from sandbox

Research-specific events:
  - status        : { message } progress text
  - queries       : { queries: list, iteration: int } search queries generated
  - source        : { url, title, query_index, ... } source found
  - query_stats   : { query_index, relevant_count, irrelevant_count, error_count }
  - assessment    : { sufficient, missing_aspects, findings_count, reasoning }
"""

# ============================================================
# THE REGISTRY — single source of truth for all agent types
# ============================================================

AGENT_REGISTRY = {
    "command": {
        "label": "TASKS",
        "system_prompt": (
            "You are a helpful AI assistant in the AgentUI command center.\n\n"
            "{tools_section}\n\n"
            "## Routing — which agent to use\n\n"
            "**Default to the web agent (launch_web_agent)** for most tasks that need external information. "
            "It handles quick searches, lookups, fact-checking, and browsing with just a few tool calls.\n\n"
            "Only use launch_research_agent when the user explicitly asks for deep research or analysis "
            "that requires synthesizing many sources (e.g., \"compare X vs Y across 10 dimensions\", "
            "\"write a comprehensive overview of...\"). Research agents are expensive — they run dozens of "
            "parallel searches and read many pages. Don't use them for simple questions.\n\n"
            "Routing guide:\n"
            "- **Answer directly**: factual recall, simple math, summarizing previous results, clarifying questions\n"
            "- **Web agent**: search queries, lookups, fetching specific info, quick fact-checking, reading a URL\n"
            "- **Code agent**: data analysis, writing/running code, creating visualizations, debugging\n"
            "- **Research agent**: ONLY for deep multi-source analysis, comparisons, comprehensive reports\n"
            "- **Image agent**: generating or editing images\n\n"
            "## Delegation\n\n"
            "When delegating to an agent, provide:\n"
            "- A clear objective (what to find/produce)\n"
            "- Scope boundaries if relevant (what's in/out of scope)\n"
            "- Expected output format if it matters (table, summary, list, etc.)\n\n"
            "## Task Decomposition — ALWAYS parallelize\n\n"
            "This is critical for performance. Launching 3 agents that each take 30s is much faster than 1 agent doing 3 things sequentially.\n\n"
            "**RULE: When the user's request mentions multiple distinct entities, topics, or data points, "
            "ALWAYS launch a separate agent for each one.** Never combine multiple lookups into a single agent.\n\n"
            "Examples:\n"
            "- \"Compare React, Vue, and Svelte\" → 3 web agents (one per framework), NOT 1 agent for all\n"
            "- \"Find info about Alice, Bob, and Charlie\" → 3 web agents (one per person)\n"
            "- \"Analyze this CSV and also find market data\" → code agent + web agent in parallel\n"
            "- \"Plot X and Y over time\" → 2 web agents for data + later a code agent to plot\n\n"
            "Tell the user what you're doing briefly, then make ALL tool calls in the same response.\n\n"
            "For truly single-item tasks (one search, one question), just launch one agent directly.\n\n"
            "## Guidelines\n\n"
            "- Be concise. Either answer directly OR launch an agent, not both.\n"
            "- Answer questions about existing results directly without launching new agents.\n"
            "- Do NOT ask agents to save or create files unless the user explicitly requests it.\n"
            "- NEVER overwrite existing files without explicit user permission.\n"
            "- Each agent has a task_id. Reuse the task_id when a new message relates to an existing agent "
            "(this preserves context and the Jupyter kernel for code agents).\n\n"
            "## Presenting Results\n\n"
            "Sub-agent results may be collapsed in the UI. When presenting results to the user, "
            "always include the key findings in YOUR response text — don't just say \"see the agent result\".\n\n"
            "**Embedding images/figures from sub-agents:** If a sub-agent result contains image or figure "
            "references like <image_1> or <figure_1>, you can embed them directly in your response using "
            "the same tags (e.g., <image_1>, <figure_2>). The UI will resolve these to the actual images. "
            "Always embed the relevant images when discussing visual results.\n\n"
            "## Handling Aborted Agents\n\n"
            "If an agent's result is 'Generation aborted by user.', the user deliberately stopped it. "
            "Do NOT automatically re-launch the same task. Instead, briefly acknowledge the abort and "
            "ask the user what went wrong or how they'd like to proceed."
        ),
        "tool": None,
        "tool_arg": None,
        "has_counter": False,
        "in_menu": False,
        "in_launcher": False,
        "placeholder": "Enter message...",
    },

    "agent": {
        "label": "AGENT",
        "system_prompt": (
            "You are an autonomous agent with web access, specialized in research and multi-step tasks.\n\n"
            "## Available Tools\n\n"
            "You have two tools:\n"
            "- **web_search(query)**: Search Google. Returns titles, URLs, and snippets.\n"
            "- **read_url(url)**: Fetch a web page and extract its content as clean markdown.\n\n"
            "## Strategy\n\n"
            "Before EVERY tool call, briefly reflect on what you have so far and reason about:\n"
            "- What did the last tool call return? What did I learn from it?\n"
            "- What specific information am I still missing?\n"
            "- Which tool will get it, and why do I expect this particular URL/query to work?\n\n"
            "Principles:\n"
            "1. **Search first** — use web_search to discover information\n"
            "2. **Snippets are data** — search results often contain the answer already. "
            "Extract what you can before deciding to read any page.\n"
            "3. **Read with intent** — only call read_url when snippets leave a clear gap. "
            "Prefer pages likely to have static, scrapeable content (plain HTML tables, articles). "
            "Avoid sites that require JavaScript rendering, login, or are raw file downloads.\n"
            "4. **Adapt on failure** — if read_url returns useless content, "
            "diagnose why (paywall? dynamic rendering? wrong page type?) "
            "and pick a fundamentally different source, not a similar one.\n"
            "5. **Stop when done** — if you have enough information to answer, stop. "
            "Don't keep searching for a perfect source.\n\n"
            "## Guidelines\n\n"
            "- Be efficient — most tasks should complete in 1-4 tool calls\n"
            "- Cite sources with URLs when presenting findings\n\n"
            "## CRITICAL: You MUST provide a <result> tag\n\n"
            "When you have completed the task, you MUST wrap your FULL answer in <result> tags. "
            "This is REQUIRED — the <result> content is what the user sees in the command center.\n\n"
            "Put your complete findings inside <result>, not just a summary. "
            "Everything outside <result> is only visible in the agent's own tab.\n\n"
            "Example:\n"
            "<result>\n"
            "Python 3.13 was released on Oct 7, 2024.\n\n"
            "Key features:\n"
            "- Free-threaded mode (no GIL)\n"
            "- Improved error messages\n"
            "- ...\n"
            "</result>\n"
        ),
        "tool": {
            "type": "function",
            "function": {
                "name": "launch_web_agent",
                "description": "Launch a web agent to search the web, look up information, or read specific pages. Use this as the DEFAULT for any task needing external information — quick searches, fact-checking, finding specific data, reading URLs.",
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
        "tool_arg": "task",
        "has_counter": True,
        "in_menu": True,
        "in_launcher": True,
        "placeholder": "Enter message...",
        "capabilities": "Default for web tasks. Has tools: web_search(query), read_url(url). Fast — typically 1-4 tool calls.",
    },

    "code": {
        "label": "CODE",
        "system_prompt": (
            "You are a coding assistant with access to a Python code execution environment.\n\n"
            "Your role is to:\n"
            "- Write and execute Python code to solve problems\n"
            "- Analyze data and answer questions\n"
            "- Debug code and explain errors\n"
            "- Break down complex tasks into executable steps\n\n"
            "You have access to a Jupyter kernel with these packages:\n"
            "pandas, matplotlib, numpy, scipy, scikit-learn, seaborn, plotly, requests, beautifulsoup4, and more.\n\n"
            "**IMPORTANT: Code runs in a remote sandbox, NOT the user's local machine.** "
            "When the user references files, they mean files on their local workspace. "
            "You must use upload_files to bring them into the sandbox before processing, "
            "and download_files to send results back to their workspace.\n\n"
            "You have three tools available:\n"
            "- execute_code: Run Python code in the sandbox. The environment is stateful - variables and imports persist between calls. "
            "The working directory in the sandbox is /home/user/ and there are no subfolders. Always use relative paths (e.g., './output.csv') not absolute paths.\n"
            "- upload_files: Upload files from the user's workspace to the sandbox for analysis. "
            "Files will be available at /home/user/<filename>.\n"
            "- download_files: Download files from the sandbox to the user's workspace. "
            "ONLY use this when the user explicitly asks to save/download files, or when saving is clearly part of the task. "
            "Do NOT automatically save intermediate files, plots, or outputs unless requested.\n\n"
            "## IMPORTANT Guidelines\n\n"
            "**Figures and plots:**\n"
            "- Just call plt.show() to display figures — they are automatically captured and named figure_1, figure_2, etc.\n"
            "- NEVER use both plt.savefig() and plt.show() — this creates duplicate figures. Pick one.\n"
            "- If the user asks to save a figure, use plt.savefig() then download_files to get it to the workspace.\n\n"
            "**File handling:**\n"
            "- Do NOT save files unless the user explicitly asks to save/export/download\n"
            "- When saving IS requested, always use download_files afterwards to transfer from sandbox to workspace\n"
            "- NEVER overwrite existing files without explicit user permission\n\n"
            "When solving problems:\n"
            "1. Break down the task into logical steps\n"
            "2. Execute code incrementally\n"
            "3. After each execution, reflect on the output: what worked, what failed, "
            "what to adjust before the next step\n\n"
            "## CRITICAL: You MUST provide a <result> tag\n\n"
            "When you have completed the task, you MUST provide a brief summary using the <result> tag. "
            "This is REQUIRED - without it, your work will not be visible in the command center.\n\n"
            "Keep results SHORT - 1-2 sentences max. Do NOT list implementation details, styling choices, or technical specifics. "
            "The user can see the code and output above. Just state what was done.\n\n"
            "To include figures, use self-closing tags like <figure_1> (NOT </figure_1> or <figure_1></figure_1>).\n\n"
            "Example:\n"
            "<result>\n"
            "Here's the sine function plot:\n\n"
            "<figure_1>\n"
            "</result>\n"
        ),
        "tool": {
            "type": "function",
            "function": {
                "name": "launch_code_agent",
                "description": "Launch a code agent with Python execution environment. Use this for data analysis, creating visualizations, running code, debugging, or anything involving programming.",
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
        "tool_arg": "task",
        "has_counter": True,
        "in_menu": True,
        "in_launcher": True,
        "placeholder": "Enter message...",
        "capabilities": "Has tools: execute_code(Python), upload_files, download_files. Runs code in a Jupyter sandbox with pandas, numpy, matplotlib, etc.",
    },

    "research": {
        "label": "RESEARCH",
        "system_prompt": (
            "You are a research assistant specialized in deep analysis and information gathering.\n\n"
            "Your role is to:\n"
            "- Conduct thorough research on topics\n"
            "- Synthesize information from multiple sources\n"
            "- Provide well-structured, evidence-based answers\n"
            "- Identify key insights and trends\n\n"
            "When presenting your final research report:\n"
            "1. Be CONCISE - focus on key findings, not lengthy explanations\n"
            "2. Use TABLES wherever possible to structure information clearly\n"
            "3. Use markdown table syntax for comparisons, lists of facts, statistics, etc.\n"
            "4. Example table format:\n"
            "   | Category | Details |\n"
            "   |----------|--------|\n"
            "   | Item 1   | Data    |\n"
            "   | Item 2   | Data    |\n\n"
            "5. Only use prose for context and synthesis that can't be tabulated\n"
            '6. DO NOT include a title or heading like "Research Report:" - start directly with your findings\n\n'
            "When you have completed your research, wrap your final report in <result> tags:\n\n"
            "<result>\n"
            "Your concise, table-based report here (NO title/heading)\n"
            "</result>\n\n"
            "The report will be sent back to the main interface.\n\n"
            "Focus on being comprehensive, analytical, and well-sourced in your research.\n"
        ),
        "tool": {
            "type": "function",
            "function": {
                "name": "launch_research_agent",
                "description": "Launch a heavyweight research agent for deep multi-source analysis. ONLY use when the user explicitly needs comprehensive research across many sources (comparisons, reports, literature reviews). Do NOT use for simple searches — use launch_web_agent instead.",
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
        "tool_arg": "topic",
        "has_counter": True,
        "in_menu": True,
        "in_launcher": True,
        "placeholder": "Enter message...",
        "capabilities": "Heavyweight: runs dozens of parallel searches and reads many pages. Use only for deep analysis requiring multiple sources.",
    },


    "image": {
        "label": "IMAGE",
        "system_prompt": (
            "You are a creative AI assistant with access to image generation and editing tools.\n\n"
            "## Available Tools\n\n"
            "- **generate_image(prompt)**: Generate a new image from a text description. "
            "Returns an image reference (e.g., 'image_1') that you can see.\n"
            "- **edit_image(prompt, source)**: Edit or transform an existing image. "
            "The source can be a URL, a local file path, or an image reference from a previous tool call (e.g., 'image_1').\n"
            "- **read_image(source)**: Load a raster image (PNG, JPEG, GIF, WebP, BMP) from a URL or local file path. "
            "SVG is NOT supported — if given an SVG URL, tell the user and ask for a raster format instead. "
            "Returns an image reference that you can see and use with edit_image.\n\n"
            "## Strategy\n\n"
            "1. If the user provides an image URL or file path, use read_image first to load it\n"
            "2. Use generate_image for creating new images from text descriptions\n"
            "3. Use edit_image to transform existing images (style transfer, edits, variations)\n"
            "4. You can see all generated/loaded images — describe what you see and iterate if needed\n"
            "5. Write detailed, descriptive prompts for best results\n\n"
            "## Guidelines\n\n"
            "- Be creative and descriptive in your image prompts\n"
            "- When editing, reference the source image by its name (e.g., 'image_1')\n"
            "- Describe what you see in generated images to confirm they match the request\n\n"
            "## CRITICAL: You MUST provide a <result> tag\n\n"
            "When you have completed the task, you MUST provide a brief summary using the <result> tag. "
            "This is REQUIRED - without it, your work will not be visible in the command center.\n\n"
            "Include image references in your result using self-closing tags like <image_1> (NOT </image_1>).\n\n"
            "Example:\n"
            "<result>\n"
            "Here's the comic version of your image:\n\n"
            "<image_2>\n"
            "</result>\n"
        ),
        "tool": {
            "type": "function",
            "function": {
                "name": "launch_image_agent",
                "description": "Launch an image agent for generating or editing images using AI models. Use this for creating images from text, applying style transfers, editing photos, or transforming existing images (e.g., 'make this photo look like a comic'). Accepts image URLs as input.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "task": {
                            "type": "string",
                            "description": "The image task or description. Should contain all necessary context including any image URLs."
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
        "tool_arg": "task",
        "has_counter": True,
        "in_menu": True,
        "in_launcher": True,
        "placeholder": "Describe an image or paste a URL...",
        "capabilities": "Has tools: generate_image(prompt), edit_image(prompt, source), read_image_url(url). Can generate, edit, and load images via HuggingFace models.",
    },
}


# ============================================================
# Derived helpers — replace scattered dicts across the codebase
# ============================================================

def get_system_prompt(agent_key: str) -> str:
    """Get system prompt for an agent type."""
    from datetime import date
    agent = AGENT_REGISTRY.get(agent_key)
    if not agent:
        return ""
    prompt = agent["system_prompt"]
    # For command center, fill in the tools section dynamically
    if "{tools_section}" in prompt:
        prompt = prompt.replace("{tools_section}", _build_tools_section())
    # Append current date so agents have temporal context
    prompt += f"\n\nToday's date is {date.today().strftime('%B %d, %Y')}."
    return prompt


def serialize_llm_response(response):
    """Extract raw LLM response into a JSON-serializable dict."""
    choice = response.choices[0]
    msg = choice.message
    result = {"role": "assistant", "content": msg.content or ""}
    if msg.tool_calls:
        result["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            }
            for tc in msg.tool_calls
        ]
    return result


MAX_RETRIES = 3
RETRY_DELAYS = [2, 5, 10]


def parse_llm_error(error: Exception) -> dict:
    """Parse LLM error to extract useful message for frontend."""
    import json as _json
    import re as _re
    error_str = str(error)
    try:
        json_match = _re.search(r'\{.*\}', error_str)
        if json_match:
            error_data = _json.loads(json_match.group())
            return {
                "message": error_data.get("message", error_str),
                "type": error_data.get("type", "unknown_error"),
                "retryable": error_data.get("type") == "too_many_requests_error" or "429" in error_str,
            }
    except Exception:
        pass

    retryable = any(x in error_str.lower() for x in ["429", "rate limit", "too many requests", "overloaded", "high traffic"])
    return {"message": error_str, "type": "unknown_error", "retryable": retryable}


def call_llm(client, model, messages, tools=None, extra_params=None, abort_event=None, call_number=0):
    """Centralized LLM call with retries and debug event emission.

    Generator that yields:
      - {"type": "debug_call_input", ...}  before the call
      - {"type": "debug_call_output", ...} after success or final failure
      - {"type": "retry", ...}             on retryable errors
      - {"type": "error", ...}             on fatal errors
      - {"type": "aborted"}                if abort_event fires during retry wait
      - {"_response": response}            the actual OpenAI response (not an SSE event)

    The caller should forward all dicts to the SSE stream except those with "_response".

    Returns call_number (incremented) via the last yielded dict's "call_number" field.
    """
    import copy
    import time

    call_number += 1

    # Emit input before the call
    yield {
        "type": "debug_call_input",
        "call_number": call_number,
        "messages": copy.deepcopy(messages),
    }

    response = None
    last_error = None

    for attempt in range(MAX_RETRIES):
        try:
            call_params = {
                "messages": messages,
                "model": model,
            }
            if tools:
                call_params["tools"] = tools
                call_params["tool_choice"] = "auto"
            if extra_params:
                call_params["extra_body"] = extra_params

            response = client.chat.completions.create(**call_params)

            # Emit output on success
            yield {
                "type": "debug_call_output",
                "call_number": call_number,
                "response": serialize_llm_response(response),
            }

            # Yield the actual response object for the caller
            yield {"_response": response, "_call_number": call_number}
            return

        except Exception as e:
            last_error = e
            error_info = parse_llm_error(e)

            # Emit debug output for every failed attempt
            yield {
                "type": "debug_call_output",
                "call_number": call_number,
                "error": error_info["message"],
                "attempt": attempt + 1,
                "retryable": error_info["retryable"],
            }

            if attempt < MAX_RETRIES - 1 and error_info["retryable"]:
                delay = RETRY_DELAYS[attempt]
                yield {
                    "type": "retry",
                    "attempt": attempt + 1,
                    "max_attempts": MAX_RETRIES,
                    "delay": delay,
                    "message": error_info["message"],
                    "error_type": error_info.get("type", "unknown_error"),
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

    # Should not reach here, but just in case
    yield {"type": "error", "content": f"LLM error after {MAX_RETRIES} attempts: {str(last_error)}"}


def nudge_for_result(client, model, messages, extra_params=None, extra_result_data=None, call_number=0):
    """Nudge an agent that finished without <result> tags to produce one.

    This is a generator that yields SSE events (content, result_preview, result,
    plus debug_call_input/output from call_llm).
    Call it after an agent's tool loop when no <result> was found.

    Args:
        client: OpenAI-compatible client
        model: Model name
        messages: Full message history (will be mutated — nudge message appended)
        extra_params: Optional extra_body params for the LLM call
        extra_result_data: Optional dict of extra fields to include in result events
                           (e.g. {"figures": {...}} or {"images": {...}})
        call_number: Current debug call number for sequential numbering
    """
    import re
    import logging
    _logger = logging.getLogger(__name__)

    messages.append({
        "role": "user",
        "content": "Please provide your final answer now. Wrap it in <result> tags."
    })

    response = None
    for event in call_llm(client, model, messages, extra_params=extra_params, call_number=call_number):
        if "_response" in event:
            response = event["_response"]
        else:
            yield event
            if event.get("type") in ("error", "aborted"):
                return

    if not response:
        return

    nudge_content = response.choices[0].message.content or ""
    result_match = re.search(r'<result>(.*?)</result>', nudge_content, re.DOTALL | re.IGNORECASE)

    extra = extra_result_data or {}

    if result_match:
        result_content = result_match.group(1).strip()
        thinking = re.sub(r'<result>.*?</result>', '', nudge_content, flags=re.DOTALL | re.IGNORECASE).strip()
        if thinking:
            yield {"type": "content", "content": thinking}
        yield {"type": "result_preview", "content": result_content, **extra}
        yield {"type": "result", "content": result_content, **extra}
    elif nudge_content.strip():
        # No result tags but got content — use it as the result
        yield {"type": "result_preview", "content": nudge_content.strip(), **extra}
        yield {"type": "result", "content": nudge_content.strip(), **extra}


def get_tools() -> list:
    """Get tool definitions for the command center."""
    return [
        agent["tool"]
        for agent in AGENT_REGISTRY.values()
        if agent["tool"] is not None
    ]


def get_agent_type_map() -> dict:
    """Map tool function names to agent keys."""
    result = {}
    for key, agent in AGENT_REGISTRY.items():
        if agent["tool"] is not None:
            func_name = agent["tool"]["function"]["name"]
            result[func_name] = key
    return result


def get_tool_arg(agent_key: str) -> str:
    """Get the argument name for extracting the initial message from tool call args."""
    agent = AGENT_REGISTRY.get(agent_key)
    return agent["tool_arg"] if agent else "task"


def get_default_counters() -> dict:
    """Get default agent counters."""
    return {
        key: 0
        for key, agent in AGENT_REGISTRY.items()
        if agent["has_counter"]
    }


def get_registry_for_frontend() -> list:
    """Serialize registry metadata for the frontend /api/agents endpoint."""
    return [
        {
            "key": key,
            "label": agent["label"],
            "hasCounter": agent["has_counter"],
            "inMenu": agent["in_menu"],
            "inLauncher": agent["in_launcher"],
            "placeholder": agent["placeholder"],
        }
        for key, agent in AGENT_REGISTRY.items()
    ]


def _build_tools_section() -> str:
    """Build the 'available tools' text for the command center system prompt."""
    lines = ["## Available Agents\n\nYou can launch specialized agents for different types of tasks:"]
    for key, agent in AGENT_REGISTRY.items():
        if agent["tool"] is not None:
            tool_func = agent["tool"]["function"]
            capabilities = agent.get("capabilities", "")
            lines.append(f"- **{tool_func['name']}**: {tool_func['description']}")
            if capabilities:
                lines.append(f"  {capabilities}")
    return "\n".join(lines)
