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

Return ONLY a JSON object with this structure:
{{"sufficient": true/false, "missing_aspects": ["aspect 1", "aspect 2"]}}"""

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

    return {"sufficient": len(findings) >= 5, "missing_aspects": []}


def generate_final_report(client, model: str, user_question: str, findings: List[Dict]) -> str:
    """Generate final research report"""
    findings_text = "\n\n".join([
        f"Source {i+1}: {f['source']}\n{f['analysis']}"
        for i, f in enumerate(findings)
    ])

    prompt = f"""Research Question: "{user_question}"

All information gathered from {len(findings)} sources:

{findings_text}

Write a comprehensive, well-structured report that:
1. Directly answers the research question
2. Synthesizes information from multiple sources
3. Includes specific facts, data, and insights
4. Cites sources where appropriate (e.g., "According to [source]...")
5. Is organized with clear sections/paragraphs

Your report:"""

    messages = [{"role": "user", "content": prompt}]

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
    max_websites: int = 50
):
    """
    Stream deep research results with progress updates

    Yields:
        dict: Updates with type 'progress', 'source', 'thinking', 'report', 'done', or 'error'
    """
    findings = []
    websites_visited = 0
    iteration = 0

    yield {
        "type": "status",
        "message": f"Starting research on: {question}",
        "iteration": 0,
        "total_iterations": max_iterations
    }

    while iteration < max_iterations and websites_visited < max_websites:
        iteration += 1

        # Generate queries
        yield {
            "type": "status",
            "message": f"Iteration {iteration}/{max_iterations}: Generating search queries...",
            "iteration": iteration,
            "total_iterations": max_iterations
        }

        existing_knowledge = "\n".join([f['analysis'] for f in findings[-3:]])
        queries = generate_queries(client, model, question, existing_knowledge)

        yield {
            "type": "queries",
            "queries": queries,
            "iteration": iteration
        }

        # Search and analyze
        for query_idx, query in enumerate(queries):
            if websites_visited >= max_websites:
                break

            yield {
                "type": "progress",
                "message": f"Searching: {query}",
                "query_index": query_idx + 1,
                "total_queries": len(queries),
                "iteration": iteration
            }

            search_results = search_web(query, serper_key, num_results=5)

            for result_idx, result in enumerate(search_results):
                if websites_visited >= max_websites:
                    break

                url = result['url']

                yield {
                    "type": "progress",
                    "message": f"Analyzing: {result['title'][:60]}...",
                    "websites_visited": websites_visited + 1,
                    "max_websites": max_websites
                }

                content = extract_content(url)
                websites_visited += 1

                if not content or len(content) < 100:
                    continue

                analysis = analyze_content(client, model, question, content, url)

                if "no relevant information" not in analysis.lower():
                    findings.append({
                        'source': url,
                        'title': result['title'],
                        'analysis': analysis
                    })

                    yield {
                        "type": "source",
                        "title": result['title'],
                        "url": url,
                        "analysis": analysis,
                        "finding_count": len(findings)
                    }

        # Assess completeness
        yield {
            "type": "status",
            "message": "Assessing research completeness...",
            "iteration": iteration,
            "findings_count": len(findings)
        }

        assessment = assess_completeness(client, model, question, findings)

        yield {
            "type": "assessment",
            "sufficient": assessment.get('sufficient', False),
            "missing_aspects": assessment.get('missing_aspects', []),
            "findings_count": len(findings)
        }

        if assessment.get('sufficient', False):
            yield {
                "type": "status",
                "message": "Research complete! Generating final report...",
            }
            break

    # Generate final report
    if findings:
        report = generate_final_report(client, model, question, findings)

        yield {
            "type": "report",
            "content": report,
            "sources_count": len(findings),
            "websites_visited": websites_visited
        }
    else:
        yield {
            "type": "error",
            "content": "No relevant information found. Please try a different question."
        }

    yield {"type": "done"}
