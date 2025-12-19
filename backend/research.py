"""
Research notebook backend - handles deep research with web search
"""
import json
import os
from typing import List, Dict, Optional
import requests
import trafilatura


def search_web(query: str, api_key: str, num_results: int = 10) -> List[Dict[str, str]]:
    """Search the web using Serper API"""
    url = "https://google.serper.dev/search"
    payload = json.dumps({"q": query, "num": num_results})
    headers = {
        'X-API-KEY': api_key,
        'Content-Type': 'application/json'
    }

    try:
        response = requests.post(url, headers=headers, data=payload, timeout=10)

        if response.status_code != 200:
            return []

        data = response.json()
        results = []
        for item in data.get('organic', []):
            results.append({
                'title': item.get('title', ''),
                'url': item.get('link', ''),
                'snippet': item.get('snippet', '')
            })
        return results
    except Exception as e:
        print(f"Search error: {e}")
        return []


def extract_content(url: str) -> Optional[str]:
    """Extract main content from a URL"""
    try:
        downloaded = trafilatura.fetch_url(url)
        if downloaded is None:
            return None
        text = trafilatura.extract(
            downloaded,
            include_comments=False,
            include_tables=False,
            no_fallback=False
        )
        return text
    except Exception as e:
        print(f"Content extraction error for {url}: {e}")
        return None


def generate_queries(client, model: str, user_question: str, existing_knowledge: str = "") -> List[str]:
    """Generate search queries using LLM"""
    prompt = f"""Given this research question: "{user_question}"

{f"Current knowledge gathered: {existing_knowledge}" if existing_knowledge else ""}

Generate 3-5 specific, targeted search queries that would help answer this question.
Focus on aspects not yet covered or that need more depth.

Return ONLY a JSON array of query strings, nothing else.
Example: ["query 1", "query 2", "query 3"]"""

    messages = [{"role": "user", "content": prompt}]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=500,
            temperature=0.7,
        )

        content = response.choices[0].message.content

        # Extract JSON array
        start = content.find('[')
        end = content.rfind(']') + 1
        if start != -1 and end > start:
            json_str = content[start:end]
            queries = json.loads(json_str)
            return queries[:5]
    except Exception as e:
        print(f"Query generation error: {e}")

    return [user_question]


def analyze_content(client, model: str, user_question: str, content: str, source_url: str) -> str:
    """Analyze content for relevance to research question"""
    prompt = f"""Research Question: "{user_question}"

Source: {source_url}

Content:
{content[:4000]}

Extract ONLY the information relevant to answering the research question.
Be concise and factual. Include specific claims, data, or insights.
If nothing is relevant, return "No relevant information found."

Your analysis:"""

    messages = [{"role": "user", "content": prompt}]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=800,
            temperature=0.5,
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"Analysis error: {e}")
        return "Error analyzing content"


def assess_completeness(client, model: str, user_question: str, findings: List[Dict]) -> Dict:
    """Assess if we have enough information"""
    findings_text = "\n\n".join([f"Source: {f['source']}\n{f['analysis']}" for f in findings])

    prompt = f"""Research Question: "{user_question}"

Information gathered so far:
{findings_text}

Evaluate:
1. Do we have sufficient information to answer the question? (yes/no)
2. What key aspects are still missing or need more depth?
3. Provide a brief reasoning (1-2 sentences) about whether to continue or finish.

Return ONLY a JSON object with this structure:
{{"sufficient": true/false, "missing_aspects": ["aspect 1", "aspect 2"], "reasoning": "brief explanation"}}"""

    messages = [{"role": "user", "content": prompt}]

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=500,
            temperature=0.3,
        )

        content = response.choices[0].message.content

        # Extract JSON
        start = content.find('{')
        end = content.rfind('}') + 1
        if start != -1 and end > start:
            json_str = content[start:end]
            return json.loads(json_str)
    except Exception as e:
        print(f"Assessment error: {e}")

    return {"sufficient": len(findings) >= 5, "missing_aspects": [], "reasoning": "Default assessment based on findings count."}


def generate_final_report(client, model: str, user_question: str, findings: List[Dict], system_prompt: str = "") -> str:
    """Generate final research report"""
    findings_text = "\n\n".join([
        f"Source {i+1}: {f['source']}\n{f['analysis']}"
        for i, f in enumerate(findings)
    ])

    prompt = f"""Research Question: "{user_question}"

All information gathered from {len(findings)} sources:

{findings_text}

Write a concise, well-structured report following the guidelines in your system instructions. Remember to use tables where appropriate and wrap your final report in <result> tags."""

    messages = [{"role": "user", "content": prompt}]
    if system_prompt:
        messages.insert(0, {"role": "system", "content": system_prompt})

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            max_tokens=3000,
            temperature=0.7,
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"Report generation error: {e}")
        return "Error generating report"


def stream_research(
    client,
    model: str,
    question: str,
    serper_key: str,
    max_iterations: int = 5,
    max_websites: int = 50,
    system_prompt: str = "",
    sub_agent_model: Optional[str] = None,
    parallel_workers: int = 8,
    sub_agent_client=None  # Optional separate client for sub-agent
):
    """
    Stream deep research results with progress updates

    Args:
        sub_agent_model: Smaller/faster model for analyzing individual web pages. If None, uses main model.
        parallel_workers: Number of parallel workers for extract+analyze operations
        sub_agent_client: Optional separate OpenAI client for sub-agent (if using different endpoint)

    Yields:
        dict: Updates with type 'progress', 'source', 'query_stats', 'report', 'result', 'result_preview', 'done', or 'error'
    """
    import concurrent.futures
    import re
    from collections import defaultdict

    findings = []
    websites_visited = 0
    iteration = 0

    # Use sub-agent model/client for analysis if provided, otherwise use main
    analysis_model = sub_agent_model if sub_agent_model else model
    analysis_client = sub_agent_client if sub_agent_client else client

    yield {
        "type": "status",
        "message": f"Starting research: {question}"
    }

    while iteration < max_iterations and websites_visited < max_websites:
        iteration += 1

        # Generate queries
        yield {
            "type": "status",
            "message": "Generating search queries..."
        }

        existing_knowledge = "\n".join([f['analysis'] for f in findings[-3:]])
        queries = generate_queries(client, model, question, existing_knowledge)

        yield {
            "type": "queries",
            "queries": queries,
            "iteration": iteration
        }

        # Collect all search results for all queries in parallel
        query_results = {}  # query_index -> list of results
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            future_to_query_idx = {
                executor.submit(search_web, query, serper_key, num_results=5): idx
                for idx, query in enumerate(queries)
            }

            for future in concurrent.futures.as_completed(future_to_query_idx):
                query_idx = future_to_query_idx[future]
                try:
                    results = future.result()
                    query_results[query_idx] = results
                except Exception as e:
                    print(f"Search failed for query {query_idx}: {e}")
                    query_results[query_idx] = []

        # Interleave results from all queries
        interleaved_urls = []
        max_results = max((len(results) for results in query_results.values()), default=0)

        for result_idx in range(max_results):
            for query_idx in range(len(queries)):
                if query_idx in query_results and result_idx < len(query_results[query_idx]):
                    result = query_results[query_idx][result_idx]
                    interleaved_urls.append({
                        'query_index': query_idx,
                        'query_text': queries[query_idx],
                        'url': result['url'],
                        'title': result['title']
                    })

        # Track stats per query
        query_stats = defaultdict(lambda: {'relevant': 0, 'irrelevant': 0, 'error': 0})

        # Process URLs in parallel with interleaved order
        def process_url(url_data):
            """Extract content and analyze for a single URL"""
            query_idx = url_data['query_index']
            query_text = url_data['query_text']
            url = url_data['url']
            title = url_data['title']

            try:
                # Extract content
                content = extract_content(url)

                if not content or len(content) < 100:
                    return {
                        'query_index': query_idx,
                        'query_text': query_text,
                        'title': title,
                        'url': url,
                        'analysis': "Could not extract content from this page.",
                        'is_relevant': False,
                        'is_error': True,
                        'error_message': "Content extraction failed"
                    }

                # Analyze content using sub-agent client if available
                analysis = analyze_content(analysis_client, analysis_model, question, content, url)

                is_relevant = "no relevant information" not in analysis.lower()

                return {
                    'query_index': query_idx,
                    'query_text': query_text,
                    'title': title,
                    'url': url,
                    'analysis': analysis,
                    'is_relevant': is_relevant,
                    'is_error': False,
                    'error_message': ""
                }
            except Exception as e:
                return {
                    'query_index': query_idx,
                    'query_text': query_text,
                    'title': title,
                    'url': url,
                    'analysis': f"Error: {str(e)}",
                    'is_relevant': False,
                    'is_error': True,
                    'error_message': str(e)
                }

        # Process all URLs in parallel with progress updates
        with concurrent.futures.ThreadPoolExecutor(max_workers=parallel_workers) as executor:
            futures = {executor.submit(process_url, url_data): url_data for url_data in interleaved_urls[:max_websites - websites_visited]}

            for future in concurrent.futures.as_completed(futures):
                if websites_visited >= max_websites:
                    break

                try:
                    result = future.result()
                    websites_visited += 1

                    # Update stats
                    if result['is_error']:
                        query_stats[result['query_index']]['error'] += 1
                    elif result['is_relevant']:
                        query_stats[result['query_index']]['relevant'] += 1
                        # Add to findings
                        findings.append({
                            'source': result['url'],
                            'title': result['title'],
                            'analysis': result['analysis']
                        })
                    else:
                        query_stats[result['query_index']]['irrelevant'] += 1

                    # Send source event
                    yield {
                        "type": "source",
                        "query_index": result['query_index'],
                        "query_text": result['query_text'],
                        "title": result['title'],
                        "url": result['url'],
                        "analysis": result['analysis'],
                        "finding_count": len(findings),
                        "is_relevant": result['is_relevant'],
                        "is_error": result['is_error'],
                        "error_message": result['error_message']
                    }

                    # Send updated stats for this query
                    stats = query_stats[result['query_index']]
                    yield {
                        "type": "query_stats",
                        "query_index": result['query_index'],
                        "relevant_count": stats['relevant'],
                        "irrelevant_count": stats['irrelevant'],
                        "error_count": stats['error']
                    }

                except Exception as e:
                    print(f"Error processing URL: {e}")

        # Assess completeness
        if len(findings) >= 3:  # Only assess if we have some findings
            yield {
                "type": "status",
                "message": "Evaluating information gathered..."
            }

            assessment = assess_completeness(client, model, question, findings)

            yield {
                "type": "assessment",
                "sufficient": assessment.get('sufficient', False),
                "missing_aspects": assessment.get('missing_aspects', []),
                "findings_count": len(findings),
                "reasoning": assessment.get('reasoning', '')
            }

            if assessment.get('sufficient', False):
                yield {
                    "type": "status",
                    "message": "Research complete! Generating final report..."
                }
                break

    # Generate final report
    if findings:
        report = generate_final_report(client, model, question, findings, system_prompt)

        print("\n" + "="*80)
        print("RAW REPORT TEXT:")
        print("="*80)
        print(report)
        print("="*80 + "\n")

        # Parse result tags from report
        result_match = re.search(r'<result>(.*?)</result>', report, re.DOTALL)

        result_content = None
        if result_match:
            result_content = result_match.group(1).strip()
            print("\n" + "="*80)
            print("EXTRACTED RESULT CONTENT:")
            print("="*80)
            print(result_content)
            print("="*80 + "\n")
        else:
            # If no result tags, use the full report
            result_content = report
            print(f"Warning: No <result> tags found in report, using full content")

        # Send result preview to research notebook
        yield {
            "type": "result_preview",
            "content": result_content,
            "figures": {}  # Research doesn't generate figures
        }

        # Send result to command center
        yield {
            "type": "result",
            "content": result_content,
            "figures": {}
        }
    else:
        yield {
            "type": "error",
            "content": "No relevant information found. Please try a different question."
        }

    yield {"type": "done"}
