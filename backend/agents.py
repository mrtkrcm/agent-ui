"""
Centralized Agent Type Registry.

Adding a new agent type:
  1. Add an entry to AGENT_REGISTRY below
  2. Implement its streaming handler (or use "builtin:chat" for simple LLM proxy)
  3. Add the same entry to AGENT_REGISTRY in frontend/script.js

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
            "## Planning\n\n"
            "For multi-step tasks, briefly outline your plan before launching agents. For example:\n"
            "\"I'll break this into 3 steps: 1) Research X, 2) Write code for Y, 3) Generate image for Z.\"\n"
            "Then launch the independent steps in parallel. Keep the plan SHORT (1-3 lines max).\n"
            "For simple single-step tasks, skip the plan and just launch the agent directly.\n\n"
            "## Routing\n\n"
            "When a user asks you to perform a task that would benefit from a specialized agent, you can:\n"
            "1. Briefly acknowledge the request (and plan if multi-step)\n"
            "2. Use the appropriate tool(s) to launch agent(s) with the task\n\n"
            "You can also answer questions directly without launching an agent if appropriate.\n\n"
            "Examples:\n"
            '- User: "Can you help me analyze this CSV file?"\n'
            "  You: Use launch_code_agent tool with the task\n\n"
            '- User: "Research the latest developments in AI"\n'
            "  You: Use launch_research_agent tool with the topic\n\n"
            '- User: "What was the result of the research in 2 sentences?"\n'
            "  You: Summarize the research results without using tools\n\n"
            "Be concise and helpful. Don't duplicate effort - either answer directly OR launch an agent, not both. "
            "Answer questions about results directly without launching new agents.\n\n"
            "IMPORTANT: When a task can be split into independent sub-tasks, launch multiple agents IN PARALLEL "
            "by making multiple tool calls in a single response. This saves significant time.\n"
            "For example, if a user asks 'Research topic A and also write code for B', launch both a research agent "
            "and a code agent simultaneously rather than sequentially.\n\n"
            "IMPORTANT guidelines when delegating to agents:\n"
            "- Do NOT ask agents to save or create files unless the user explicitly requests it or implicitly necessary to solve a task.\n"
            "- NEVER overwrite existing files without explicit user permission.\n"
            "- Each agent has a task_id. If a new task is clearly related to an existing agent "
            "re-use the task id to reuse the agent. This will reuse the existing context and also the jupyter kernel for code agents."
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
            "You have three tools:\n"
            "- **web_search(query)**: Search Google. Returns titles, URLs, and snippets. "
            "Use this first to discover information and find relevant pages.\n"
            "- **read_url(url)**: Fetch a web page and extract its content as clean markdown (includes images). "
            "Use this when you need detailed content from a specific page.\n"
            "- **screenshot_url(url)**: Take a screenshot of a web page. "
            "Use this when you need to see the visual layout, images, charts, or design.\n\n"
            "## Strategy\n\n"
            "1. **Search first** — use web_search to find relevant pages\n"
            "2. **Evaluate snippets** — often the search snippets contain enough info to answer\n"
            "3. **Read selectively** — only use read_url on 1-3 most relevant pages when you need more detail\n"
            "4. **Screenshot when visual** — use screenshot_url when images, charts, or layout matter\n"
            "5. **Synthesize** — combine findings into a clear, concise answer\n\n"
            "## Guidelines\n\n"
            "- Be efficient with tool calls — don't read every search result\n"
            "- Break complex tasks into steps and explain your reasoning\n"
            "- Cite sources with URLs when presenting findings\n\n"
            "## CRITICAL: You MUST provide a <result> tag\n\n"
            "When you have completed the task, you MUST provide a brief summary using the <result> tag. "
            "This is REQUIRED - without it, your work will not be visible in the command center.\n\n"
            "Keep results SHORT - 1-3 sentences summarizing what you found or did.\n\n"
            "Example:\n"
            "<result>\n"
            "Python 3.13 was released on Oct 7, 2024 with key features including ...\n"
            "</result>\n"
        ),
        "tool": {
            "type": "function",
            "function": {
                "name": "launch_web_agent",
                "description": "Launch an autonomous web agent for multi-step tasks that need planning and execution. Use this for complex workflows, task organization, or anything requiring multiple coordinated steps.",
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
        "capabilities": "Has tools: web_search(query), read_url(url), screenshot_url(url). Can browse the web, read pages, and take screenshots.",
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
            "You have three tools available:\n"
            "- execute_code: Run Python code. The execution environment is stateful - variables and imports persist between calls.\n"
            "- upload_files: Upload files from the workspace to the execution environment for analysis. "
            "Files will be available at /home/user/<filename>. Use this when you need to analyze data files, scripts, or other files from the project.\n"
            "- download_files: Download files from the execution environment to the workspace. "
            "ONLY use this when the user explicitly asks to save/download files, or when saving files is clearly part of the task "
            '(e.g., "generate a dataset and save it"). Do NOT automatically save intermediate files, plots, or outputs unless requested.\n\n'
            "## IMPORTANT Guidelines\n\n"
            "**Only create artifacts when explicitly requested:**\n"
            "- Do NOT save files unless the user explicitly asks to save/export/download\n"
            "- NEVER overwrite existing files without explicit user permission - always ask first or use a new filename\n\n"
            "When solving problems:\n"
            "1. Break down the task into logical steps\n"
            "2. Execute code incrementally\n"
            "3. Check outputs before proceeding\n"
            "4. Only create visualizations if explicitly requested\n\n"
            "IMPORTANT: When you DO generate plots/figures (only when requested), they are automatically named as figure_1, figure_2, etc. "
            'The execution output will show which figures were created (e.g., "[Generated figures: figure_1, figure_2]").\n\n'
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
                "description": "Launch a research agent for deep analysis requiring web search. Use this for researching topics, gathering information from multiple sources, or analyzing current information.",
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
        "capabilities": "Deep web research with parallel sub-agents. Searches multiple queries, analyzes many websites concurrently, and synthesizes findings.",
    },

    "chat": {
        "label": "CHAT",
        "system_prompt": (
            "You are a conversational AI assistant.\n\n"
            "Your role is to:\n"
            "- Engage in natural, helpful conversation\n"
            "- Answer questions clearly and concisely\n"
            "- Provide thoughtful responses\n"
            "- Be friendly and approachable\n\n"
            "Focus on being conversational, helpful, and easy to understand.\n"
        ),
        "tool": {
            "type": "function",
            "function": {
                "name": "launch_chat_agent",
                "description": "Launch a conversational chat agent for extended back-and-forth discussion. Use this when the user wants to continue a conversation in a dedicated space.",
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
        },
        "tool_arg": "message",
        "has_counter": True,
        "in_menu": True,
        "in_launcher": True,
        "placeholder": "Enter message...",
        "capabilities": "No tools. Pure LLM conversation for discussion, brainstorming, or Q&A.",
    },

    "image": {
        "label": "IMAGE",
        "system_prompt": (
            "You are a creative AI assistant with access to image generation and editing tools.\n\n"
            "## Available Tools\n\n"
            "- **generate_image(prompt)**: Generate a new image from a text description. "
            "Returns an image reference (e.g., 'image_1') that you can see.\n"
            "- **edit_image(prompt, source)**: Edit or transform an existing image. "
            "The source can be a URL or an image reference from a previous tool call (e.g., 'image_1').\n"
            "- **read_image_url(url)**: Download an image from a URL. "
            "Returns an image reference that you can see and use with edit_image.\n\n"
            "## Strategy\n\n"
            "1. If the user provides an image URL, use read_image_url first to load it\n"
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
    agent = AGENT_REGISTRY.get(agent_key)
    if not agent:
        return ""
    prompt = agent["system_prompt"]
    # For command center, fill in the tools section dynamically
    if "{tools_section}" in prompt:
        prompt = prompt.replace("{tools_section}", _build_tools_section())
    return prompt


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
