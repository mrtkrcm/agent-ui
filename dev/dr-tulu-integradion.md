# DR-TULU Integration Specification

## Overview

Refactor the existing deep research backend (`research_notebook.py`) to use DR-TULU-8B as the driving model. The key architectural change is shifting from **orchestrator-driven** (our code decides when to search) to **model-driven** (DR-TULU decides when to call tools).

## Constraints

1. **Model served via hosted vLLM endpoint** (OpenAI-compatible API)
2. **Backend API must remain the same** - `stream_research()` yields the same event types
3. Keep existing tool implementations (`search_web`, `extract_content`) where possible

---

## Current Architecture (research_notebook.py)

```python
def stream_research(client, model, question, serper_key, max_iterations=5, ...):
    """
    Current flow:
    1. Our code calls generate_queries() to get search queries
    2. Our code executes searches in parallel
    3. Our code calls analyze_content() on each result
    4. Our code calls assess_completeness() to decide if done
    5. Our code calls generate_final_report()
    
    Yields events: status, queries, source, query_stats, assessment, result_preview, result, done, error
    """
```

**Key yield event types to preserve:**
```python
{"type": "status", "message": str}
{"type": "queries", "queries": List[str], "iteration": int}
{"type": "source", "query_index": int, "query_text": str, "title": str, "url": str, "analysis": str, "finding_count": int, "is_relevant": bool, "is_error": bool, "error_message": str}
{"type": "query_stats", "query_index": int, "relevant_count": int, "irrelevant_count": int, "error_count": int}
{"type": "assessment", "sufficient": bool, "missing_aspects": List[str], "findings_count": int, "reasoning": str}
{"type": "result_preview", "content": str, "figures": dict}
{"type": "result", "content": str, "figures": dict}
{"type": "done"}
{"type": "error", "content": str}
```

---

## DR-TULU Architecture

### System Prompt

Use this system prompt (from `unified_tool_calling_cli.yaml`):

```
You are a research assistant who answers questions through iterative reasoning and research.
Your name is DR Tulu. You are a model trained by people from the University of Washington, Allen Institute for AI, Meta, MIT, and CMU for a paper called "DR Tulu: Reinforcement Learning with Evolving Rubrics for Deep Research".

## Process
- Use <think></think> tags to show your reasoning at any point.
- Use <call_tool name="...">query</call_tool> when you need information (see tools below).
- You can alternate between thinking and searching multiple times.
- Only provide <answer></answer> tags when you have enough information for a complete response.
- Support every non-trivial claim with retrieved evidence. Wrap the exact claim span in <cite id="ID1,ID2">...</cite>, where id are snippet IDs from searched results.

## Calling Tools (<call_tool name="...">query</call_tool>)

1. google_search 
- Purpose: general web search.
- Input via: <call_tool name="google_search">your query</call_tool>
- Output: web search snippets.

2. browse_webpage 
- Purpose: open a specific URL and extract readable page text.
- Input via: <call_tool name="browse_webpage">https://example.com/article</call_tool>
- Output: webpage content.

## Tool Output
- After you issue a tool call, we will execute it and return results wrapped in <tool_output> tags.
- For web search: <tool_output><snippet id=UNIQUE_ID>content</snippet>...</tool_output>
- For web browsing: <tool_output><webpage id=UNIQUE_ID>content</webpage></tool_output>

## Answer and Citation Format
- Once you collect all necessary information, generate the final answer with <answer></answer> tags.
- In your answer, wrap supported text in <cite id="SNIPPET_ID">...</cite> using exact IDs from returned snippets.
```

### Tool Call Format (Model Output)

DR-TULU emits tool calls in this XML format:

```xml
<call_tool name="google_search">renewable energy trends 2024</call_tool>
<call_tool name="browse_webpage">https://example.com/article</call_tool>
```

### Tool Response Format (What We Inject)

After executing tools, append results in this format:

```xml
<tool_output>
<snippet id="S_abc123" url="https://example.com/page1" title="Page Title">
Content from the search result or webpage...
</snippet>
<snippet id="S_def456" url="https://example.com/page2" title="Another Title">
More content...
</snippet>
</tool_output>
```

For browse_webpage:
```xml
<tool_output>
<webpage id="W_xyz789" url="https://example.com/article" title="Article Title">
Full extracted content from the page...
</webpage>
</tool_output>
```

### Other Tags

- `<think>...</think>` - Model's reasoning (can yield as status/progress)
- `<answer>...</answer>` - Final output (yield as result)
- `<cite id="S_abc123">claim text</cite>` - Citations in the answer

---

## New Implementation

### Core Loop

```python
import re
import uuid
from typing import AsyncGenerator, Dict, Any, List, Optional

def generate_snippet_id() -> str:
    """Generate unique snippet ID"""
    return f"S_{uuid.uuid4().hex[:8]}"

def generate_webpage_id() -> str:
    """Generate unique webpage ID"""
    return f"W_{uuid.uuid4().hex[:8]}"

def parse_tool_calls(text: str) -> List[Dict[str, Any]]:
    """
    Parse <call_tool name="...">query</call_tool> from model output.
    Returns list of {"name": str, "query": str, "params": dict}
    """
    pattern = r'<call_tool\s+name="([^"]+)"([^>]*)>([^<]+)</call_tool>'
    matches = re.findall(pattern, text)
    
    tool_calls = []
    for name, params_str, query in matches:
        # Parse optional params like limit="8" year="2021-2025"
        params = {}
        param_pattern = r'(\w+)="([^"]+)"'
        for param_name, param_value in re.findall(param_pattern, params_str):
            params[param_name] = param_value
        
        tool_calls.append({
            "name": name.strip(),
            "query": query.strip(),
            "params": params
        })
    
    return tool_calls

def parse_think_blocks(text: str) -> List[str]:
    """Extract <think>...</think> content"""
    pattern = r'<think>(.*?)</think>'
    return re.findall(pattern, text, re.DOTALL)

def parse_answer(text: str) -> Optional[str]:
    """Extract <answer>...</answer> content"""
    pattern = r'<answer>(.*?)</answer>'
    match = re.search(pattern, text, re.DOTALL)
    return match.group(1).strip() if match else None

def format_search_results(results: List[Dict], query: str) -> str:
    """
    Format search results as DR-TULU tool output.
    
    Input results format (from existing search_web):
    [{"title": str, "url": str, "snippet": str}, ...]
    
    Output: <tool_output><snippet id="...">...</snippet></tool_output>
    """
    if not results:
        return "<tool_output>No results found.</tool_output>"
    
    snippets = []
    for r in results:
        snippet_id = generate_snippet_id()
        snippets.append(
            f'<snippet id="{snippet_id}" url="{r["url"]}" title="{r["title"]}">\n'
            f'{r["snippet"]}\n'
            f'</snippet>'
        )
    
    return f"<tool_output>\n" + "\n".join(snippets) + "\n</tool_output>"

def format_webpage_content(url: str, title: str, content: str) -> str:
    """
    Format extracted webpage as DR-TULU tool output.
    """
    if not content:
        return f"<tool_output>Could not extract content from {url}</tool_output>"
    
    webpage_id = generate_webpage_id()
    # Truncate very long content
    if len(content) > 8000:
        content = content[:8000] + "\n[Content truncated...]"
    
    return (
        f"<tool_output>\n"
        f'<webpage id="{webpage_id}" url="{url}" title="{title}">\n'
        f'{content}\n'
        f'</webpage>\n'
        f"</tool_output>"
    )

async def execute_tool(
    tool_name: str,
    query: str,
    params: dict,
    serper_key: str
) -> tuple[str, List[Dict]]:
    """
    Execute a tool and return (formatted_output, raw_results).
    
    Uses existing search_web() and extract_content() functions.
    """
    if tool_name == "google_search":
        # Use existing search_web function
        results = search_web(query, serper_key, num_results=params.get("limit", 10))
        formatted = format_search_results(results, query)
        return formatted, results
    
    elif tool_name == "browse_webpage":
        # query is the URL for browse_webpage
        url = query
        content = extract_content(url)
        title = url  # Could extract from content if needed
        formatted = format_webpage_content(url, title, content or "")
        return formatted, [{"url": url, "content": content}]
    
    else:
        return f"<tool_output>Unknown tool: {tool_name}</tool_output>", []


def stream_research(
    client,
    model: str,
    question: str,
    serper_key: str,
    max_tool_calls: int = 20,
    system_prompt: str = "",
    **kwargs  # Accept other params for backwards compat
):
    """
    Stream deep research results using DR-TULU.
    
    The model drives the research loop - it decides when to search,
    what to search for, and when it has enough information to answer.
    
    Yields same event types as before for API compatibility.
    """
    
    # Build system prompt
    dr_tulu_system = get_dr_tulu_system_prompt()  # See above
    if system_prompt:
        dr_tulu_system += f"\n\n{system_prompt}"
    
    messages = [
        {"role": "system", "content": dr_tulu_system},
        {"role": "user", "content": question}
    ]
    
    yield {"type": "status", "message": f"Starting research: {question}"}
    
    tool_call_count = 0
    findings = []  # Track sources for compatibility
    all_queries = []  # Track queries for compatibility
    
    while tool_call_count < max_tool_calls:
        # Call DR-TULU
        yield {"type": "status", "message": "Thinking..."}
        
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                max_tokens=4096,
                temperature=0.7,
            )
            assistant_message = response.choices[0].message.content
        except Exception as e:
            yield {"type": "error", "content": f"Model error: {str(e)}"}
            yield {"type": "done"}
            return
        
        # Parse thinking blocks and yield as status
        think_blocks = parse_think_blocks(assistant_message)
        for thought in think_blocks:
            yield {"type": "status", "message": f"Reasoning: {thought[:200]}..."}
        
        # Check for final answer
        answer = parse_answer(assistant_message)
        if answer:
            yield {"type": "status", "message": "Research complete! Generating report..."}
            yield {"type": "result_preview", "content": answer, "figures": {}}
            yield {"type": "result", "content": answer, "figures": {}}
            yield {"type": "done"}
            return
        
        # Parse and execute tool calls
        tool_calls = parse_tool_calls(assistant_message)
        
        if not tool_calls:
            # No tool calls and no answer - model might be stuck
            # Append message and continue to prompt for more
            messages.append({"role": "assistant", "content": assistant_message})
            messages.append({"role": "user", "content": "Please continue your research or provide your answer."})
            continue
        
        # Track queries for compatibility
        new_queries = [tc["query"] for tc in tool_calls if tc["name"] == "google_search"]
        if new_queries:
            all_queries.extend(new_queries)
            yield {
                "type": "queries",
                "queries": new_queries,
                "iteration": len(all_queries) // 5 + 1  # Rough iteration count
            }
        
        # Execute tools and collect results
        tool_outputs = []
        
        for i, tc in enumerate(tool_calls):
            tool_call_count += 1
            
            yield {
                "type": "status",
                "message": f"Searching: {tc['query'][:50]}..." if tc["name"] != "browse_webpage" else f"Browsing: {tc['query'][:50]}..."
            }
            
            formatted_output, raw_results = execute_tool(
                tc["name"],
                tc["query"],
                tc["params"],
                serper_key
            )
            tool_outputs.append(formatted_output)
            
            # Yield source events for compatibility
            if tc["name"] == "google_search":
                for j, result in enumerate(raw_results):
                    findings.append({
                        "source": result.get("url", ""),
                        "title": result.get("title", ""),
                        "analysis": result.get("snippet", "")
                    })
                    yield {
                        "type": "source",
                        "query_index": i,
                        "query_text": tc["query"],
                        "title": result.get("title", ""),
                        "url": result.get("url", ""),
                        "analysis": result.get("snippet", ""),
                        "finding_count": len(findings),
                        "is_relevant": True,  # DR-TULU decides relevance
                        "is_error": False,
                        "error_message": ""
                    }
            
            elif tc["name"] == "browse_webpage":
                for result in raw_results:
                    content = result.get("content", "")
                    is_error = not content
                    findings.append({
                        "source": tc["query"],
                        "title": tc["query"],
                        "analysis": content[:500] if content else "Failed to extract"
                    })
                    yield {
                        "type": "source",
                        "query_index": i,
                        "query_text": tc["query"],
                        "title": tc["query"],
                        "url": tc["query"],
                        "analysis": content[:500] if content else "Failed to extract content",
                        "finding_count": len(findings),
                        "is_relevant": not is_error,
                        "is_error": is_error,
                        "error_message": "Content extraction failed" if is_error else ""
                    }
            
            if tool_call_count >= max_tool_calls:
                break
        
        # Append assistant message and tool results to conversation
        messages.append({"role": "assistant", "content": assistant_message})
        
        # Combine all tool outputs into one user message
        combined_output = "\n\n".join(tool_outputs)
        messages.append({"role": "user", "content": combined_output})
    
    # Max tool calls reached - ask for final answer
    messages.append({
        "role": "user",
        "content": "You have reached the maximum number of tool calls. Please provide your final answer now based on the information gathered."
    })
    
    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=4096,
            temperature=0.7,
        )
        final_message = response.choices[0].message.content
        answer = parse_answer(final_message) or final_message
        
        yield {"type": "result_preview", "content": answer, "figures": {}}
        yield {"type": "result", "content": answer, "figures": {}}
    except Exception as e:
        yield {"type": "error", "content": f"Failed to generate final answer: {str(e)}"}
    
    yield {"type": "done"}


def get_dr_tulu_system_prompt() -> str:
    """Return the DR-TULU system prompt"""
    return '''You are a research assistant who answers questions through iterative reasoning and research.

## Process
- Use <think></think> tags to show your reasoning at any point.
- Use <call_tool name="...">query</call_tool> when you need information (see tools below).
- You can alternate between thinking and searching multiple times.
- Only provide <answer></answer> tags when you have enough information for a complete response.
- Support every non-trivial claim with retrieved evidence. Wrap the exact claim span in <cite id="ID1,ID2">...</cite>, where id are snippet IDs from searched results.

## Calling Tools (<call_tool name="...">query</call_tool>)

1. google_search 
- Purpose: general web search.
- Input via: <call_tool name="google_search">your query</call_tool>
- Output: web search snippets.

2. browse_webpage 
- Purpose: open a specific URL and extract readable page text.
- Input via: <call_tool name="browse_webpage">https://example.com/article</call_tool>
- Output: webpage content.

## Tool Output
- After you issue a tool call, we will execute it and return results wrapped in <tool_output> tags.
- For web search: <tool_output><snippet id=UNIQUE_ID url="..." title="...">content</snippet>...</tool_output>
- For web browsing: <tool_output><webpage id=UNIQUE_ID url="..." title="...">content</webpage></tool_output>

## Answer and Citation Format
- Once you collect all necessary information, generate the final answer with <answer></answer> tags.
- In your answer, wrap supported text in <cite id="SNIPPET_ID">...</cite> using exact IDs from returned snippets.
- Write comprehensive, well-structured answers with clear sections when appropriate.
'''
```

---

## Migration Checklist

### Keep From Original
- [x] `search_web()` function - works as-is
- [x] `extract_content()` function - works as-is  
- [x] Event yield interface - same types
- [x] Function signature of `stream_research()` - mostly same params

### Remove/Replace
- [ ] `generate_queries()` - DR-TULU generates its own
- [ ] `analyze_content()` - DR-TULU does this internally
- [ ] `assess_completeness()` - DR-TULU decides when done
- [ ] `generate_final_report()` - DR-TULU generates answer directly
- [ ] Iteration loop logic - replaced by model-driven loop
- [ ] ThreadPoolExecutor parallelism - can keep for tool execution, but loop is sequential

### New Components
- [ ] `parse_tool_calls()` - parse DR-TULU XML output
- [ ] `parse_think_blocks()` - extract reasoning
- [ ] `parse_answer()` - extract final answer
- [ ] `format_search_results()` - format for DR-TULU
- [ ] `format_webpage_content()` - format for DR-TULU
- [ ] `execute_tool()` - unified tool execution
- [ ] `get_dr_tulu_system_prompt()` - system prompt

---

## Testing

### Basic Test
```python
from openai import OpenAI

client = OpenAI(
    base_url="https://your-vllm-endpoint/v1",
    api_key="your-key"
)

for event in stream_research(
    client=client,
    model="rl-research/DR-Tulu-8B",
    question="What are the latest developments in quantum computing?",
    serper_key="your-serper-key",
    max_tool_calls=10
):
    print(event["type"], event.get("message", event.get("content", ""))[:100])
```

### Verify Event Compatibility
Ensure the UI receives the same event types it expects:
- `status` with `message`
- `queries` with `queries` list
- `source` with url, title, analysis, etc.
- `result` with `content`
- `done`

---

## Optional Enhancements

### 1. Async Version
Convert to async for better performance:
```python
async def stream_research_async(...):
    async for event in ...:
        yield event
```

### 2. Parallel Tool Execution
When DR-TULU emits multiple tool calls, execute them in parallel:
```python
import asyncio

async def execute_tools_parallel(tool_calls, serper_key):
    tasks = [execute_tool(tc["name"], tc["query"], tc["params"], serper_key) for tc in tool_calls]
    return await asyncio.gather(*tasks)
```

### 3. Streaming Model Output
If vLLM supports streaming, yield thinking in real-time:
```python
for chunk in client.chat.completions.create(..., stream=True):
    # Parse partial output for <think> tags
    # Yield status updates as thinking happens
```

### 4. Add snippet_search Tool
If you want scientific paper search (Semantic Scholar):
```python
def search_papers(query: str, s2_api_key: str, limit: int = 5, year: str = None) -> List[Dict]:
    # Implement Semantic Scholar API call
    pass
```

---

## Model Configuration

### vLLM Serving
```bash
vllm serve rl-research/DR-Tulu-8B \
    --dtype auto \
    --port 8000 \
    --max-model-len 40960
```

### Client Configuration
```python
client = OpenAI(
    base_url="https://your-endpoint/v1",
    api_key="your-api-key"  # or "EMPTY" for local vLLM
)
```

### Recommended Parameters
- `max_tokens`: 4096 (for reasoning + tool calls)
- `temperature`: 0.7 (as used in DR-TULU training)
- `max_tool_calls`: 10-20 (DR-TULU averages ~4.3 per query)