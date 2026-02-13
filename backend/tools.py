"""
Centralized Tool Definitions & Execution Functions.

All OpenAI function-calling tool definitions live here.
Agent handlers compose tools by importing what they need:

    from tools import execute_code, upload_files, download_files
    TOOLS = [execute_code, upload_files, download_files]

Execution functions for tools that run server-side (web tools)
are also defined here, prefixed with `execute_`.
"""

import base64
import io
import json
import logging
from typing import List, Dict, Optional
from urllib.parse import urljoin, urlparse

import httpx
import requests

logger = logging.getLogger(__name__)


# ============================================================
# Code execution tools (used by code notebook)
# ============================================================

execute_code = {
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

upload_files = {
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
}

download_files = {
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


# ============================================================
# Web tools (used by agent notebook)
# ============================================================

web_search = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "Search the web using Google. Returns titles, URLs, and short snippets for each result. Use this to find information, discover relevant pages, and get an overview of a topic.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query"
                },
                "num_results": {
                    "type": "integer",
                    "description": "Number of results to return (default: 5, max: 10)",
                    "default": 5
                }
            },
            "required": ["query"]
        }
    }
}

read_url = {
    "type": "function",
    "function": {
        "name": "read_url",
        "description": "Fetch a web page and extract its main content as clean markdown. Includes text, headings, links, and image references. Use this when you need detailed content from a specific page.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The URL to read"
                }
            },
            "required": ["url"]
        }
    }
}

screenshot_url = {
    "type": "function",
    "function": {
        "name": "screenshot_url",
        "description": "Take a screenshot of a web page. Use this when you need to see the visual layout, images, charts, or design of a page. The screenshot will be sent to you as an image.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The URL to screenshot"
                }
            },
            "required": ["url"]
        }
    }
}


# ============================================================
# Web tool execution functions
# ============================================================

_USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def execute_web_search(query: str, serper_key: str, num_results: int = 5) -> str:
    """Search via Serper API, return formatted results as JSON string."""
    url = "https://google.serper.dev/search"
    payload = json.dumps({"q": query, "num": min(num_results, 10)})
    headers = {
        "X-API-KEY": serper_key,
        "Content-Type": "application/json"
    }

    try:
        response = requests.post(url, headers=headers, data=payload, timeout=10)
        if response.status_code != 200:
            return json.dumps({"error": f"Search API returned status {response.status_code}"})

        data = response.json()
        results = []
        for item in data.get("organic", []):
            results.append({
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", "")
            })
        return json.dumps(results, indent=2)
    except Exception as e:
        logger.error(f"Web search error: {e}")
        return json.dumps({"error": str(e)})


def execute_read_url(url: str) -> str:
    """Fetch URL and extract main content as markdown with images."""
    try:
        from readability import Document
        from markdownify import markdownify
    except ImportError:
        return "Error: readability-lxml and markdownify packages required. Install with: pip install readability-lxml markdownify"

    try:
        resp = httpx.get(
            url,
            follow_redirects=True,
            timeout=15,
            headers={"User-Agent": _USER_AGENT}
        )
        if resp.status_code != 200:
            return f"Error: HTTP {resp.status_code} fetching {url}"

        doc = Document(resp.text)
        title = doc.title()
        content_html = doc.summary()

        # Convert to markdown (preserves images as ![alt](src))
        md = markdownify(content_html, strip=["script", "style"])

        # Resolve relative image URLs to absolute
        parsed_base = urlparse(url)
        base_url = f"{parsed_base.scheme}://{parsed_base.netloc}"

        def resolve_url(match):
            img_url = match.group(2)
            if img_url.startswith(("http://", "https://", "data:")):
                return match.group(0)
            absolute = urljoin(url, img_url)
            return f"![{match.group(1)}]({absolute})"

        import re
        md = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', resolve_url, md)

        # Clean up excessive whitespace
        md = re.sub(r'\n{3,}', '\n\n', md).strip()

        # Truncate if very long
        max_len = 15000
        if len(md) > max_len:
            md = md[:max_len] + f"\n\n[Content truncated - {len(md)} chars total]"

        return f"# {title}\n\n{md}" if title else md
    except Exception as e:
        logger.error(f"Read URL error for {url}: {e}")
        return f"Error reading {url}: {str(e)}"


def execute_screenshot_url(url: str) -> Optional[str]:
    """Take a screenshot of a URL using Playwright, return base64 PNG."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return None  # Caller should handle gracefully

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto(url, wait_until="networkidle", timeout=15000)
            screenshot_bytes = page.screenshot(full_page=False)
            browser.close()
            return base64.b64encode(screenshot_bytes).decode("utf-8")
    except Exception as e:
        logger.error(f"Screenshot error for {url}: {e}")
        return None


# ============================================================
# Image tools (used by image notebook)
# ============================================================

generate_image = {
    "type": "function",
    "function": {
        "name": "generate_image",
        "description": "Generate an image from a text prompt. Returns an image reference name (e.g., 'image_1') that you can see and use with edit_image.",
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "Detailed text description of the image to generate"
                },
                "model": {
                    "type": "string",
                    "description": "HuggingFace model to use (default: black-forest-labs/FLUX.1-schnell)",
                    "default": "black-forest-labs/FLUX.1-schnell"
                }
            },
            "required": ["prompt"]
        }
    }
}

edit_image = {
    "type": "function",
    "function": {
        "name": "edit_image",
        "description": "Edit or transform an existing image using a text prompt. The source can be a URL (https://...) or a reference to a previously generated/loaded image (e.g., 'image_1').",
        "parameters": {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "Text description of the edit or transformation to apply"
                },
                "source": {
                    "type": "string",
                    "description": "Image URL or reference name from a previous tool call (e.g., 'image_1')"
                },
                "model": {
                    "type": "string",
                    "description": "HuggingFace model to use (default: black-forest-labs/FLUX.1-Kontext-dev)",
                    "default": "black-forest-labs/FLUX.1-Kontext-dev"
                }
            },
            "required": ["prompt", "source"]
        }
    }
}

read_image_url = {
    "type": "function",
    "function": {
        "name": "read_image_url",
        "description": "Download an image from a URL. Returns an image reference name (e.g., 'image_1') that you can see and use with edit_image.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The image URL to download"
                }
            },
            "required": ["url"]
        }
    }
}


# ============================================================
# Image tool execution functions
# ============================================================

def execute_generate_image(prompt: str, hf_token: str, model: str = "black-forest-labs/FLUX.1-schnell") -> Optional[str]:
    """Text-to-image via HF InferenceClient. Returns base64 PNG or None on error."""
    try:
        from huggingface_hub import InferenceClient
    except ImportError:
        logger.error("huggingface_hub not installed")
        return None

    try:
        client = InferenceClient(token=hf_token)
        image = client.text_to_image(prompt, model=model)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")
    except Exception as e:
        logger.error(f"Generate image error: {e}")
        return None


def execute_edit_image(prompt: str, source_image_bytes: bytes, hf_token: str, model: str = "black-forest-labs/FLUX.1-Kontext-dev") -> Optional[str]:
    """Image-to-image via HF InferenceClient. source_image_bytes is raw image data. Returns base64 PNG or None."""
    try:
        from huggingface_hub import InferenceClient
        from PIL import Image
    except ImportError:
        logger.error("huggingface_hub or Pillow not installed")
        return None

    try:
        client = InferenceClient(token=hf_token)
        input_image = Image.open(io.BytesIO(source_image_bytes))
        result = client.image_to_image(input_image, prompt=prompt, model=model)
        buffer = io.BytesIO()
        result.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")
    except Exception as e:
        logger.error(f"Edit image error: {e}")
        return None


def execute_read_image_url(url: str) -> Optional[str]:
    """Download image from URL, return base64 string or None on error."""
    try:
        resp = httpx.get(
            url,
            follow_redirects=True,
            timeout=15,
            headers={"User-Agent": _USER_AGENT}
        )
        if resp.status_code != 200:
            logger.error(f"Read image URL error: HTTP {resp.status_code} for {url}")
            return None
        return base64.b64encode(resp.content).decode("utf-8")
    except Exception as e:
        logger.error(f"Read image URL error for {url}: {e}")
        return None
