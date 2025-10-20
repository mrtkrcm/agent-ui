import os
import json
import requests
from typing import List, Dict, Optional
from huggingface_hub import InferenceClient
import trafilatura

MODEL = "Qwen/Qwen2.5-72B-Instruct"
MAX_WEBSITES = 200
SERPER_API_KEY = os.getenv("SERPER_API_KEY")
HF_API_KEY = os.getenv("HF_API_KEY")

def call_llm(messages: List[Dict[str, str]], max_tokens: int = 2000) -> str:
    client = InferenceClient(api_key=HF_API_KEY)
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        max_tokens=max_tokens,
        temperature=0.7,
    )
    return response.choices[0].message.content

def search_web(query: str, num_results: int = 10) -> List[Dict[str, str]]:
    url = "https://google.serper.dev/search"
    payload = json.dumps({"q": query, "num": num_results})
    headers = {
        'X-API-KEY': SERPER_API_KEY,
        'Content-Type': 'application/json'
    }
    response = requests.post(url, headers=headers, data=payload)
    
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

def extract_content(url: str) -> Optional[str]:
    try:
        downloaded = trafilatura.fetch_url(url)
        if downloaded is None:
            return None
        text = trafilatura.extract(downloaded, include_comments=False, include_tables=False, no_fallback=False)
        return text
    except:
        return None

def generate_queries(user_question: str, existing_knowledge: str = "") -> List[str]:
    prompt = f"""Given this research question: "{user_question}"

{"Current knowledge gathered: " + existing_knowledge if existing_knowledge else ""}

Generate 3-5 specific, targeted search queries that would help answer this question.
Focus on aspects not yet covered or that need more depth.

Return ONLY a JSON array of query strings, nothing else.
Example: ["query 1", "query 2", "query 3"]"""

    messages = [{"role": "user", "content": prompt}]
    response = call_llm(messages, max_tokens=500)
    
    try:
        start = response.find('[')
        end = response.rfind(']') + 1
        if start != -1 and end > start:
            json_str = response[start:end]
            queries = json.loads(json_str)
            return queries[:5]
    except:
        pass
    
    return [user_question]

def analyze_content(user_question: str, content: str, source_url: str) -> str:
    prompt = f"""Research Question: "{user_question}"

Source: {source_url}

Content:
{content[:4000]}

Extract ONLY the information relevant to answering the research question.
Be concise and factual. Include specific claims, data, or insights.
If nothing is relevant, return "No relevant information found."

Your analysis:"""

    messages = [{"role": "user", "content": prompt}]
    return call_llm(messages, max_tokens=800)

def assess_completeness(user_question: str, findings: List[Dict]) -> Dict:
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
    response = call_llm(messages, max_tokens=500)
    
    try:
        start = response.find('{')
        end = response.rfind('}') + 1
        if start != -1 and end > start:
            json_str = response[start:end]
            return json.loads(json_str)
    except:
        pass
    
    return {"sufficient": len(findings) >= 5, "missing_aspects": []}

def generate_final_report(user_question: str, findings: List[Dict]) -> str:
    findings_text = "\n\n".join([f"Source {i+1}: {f['source']}\n{f['analysis']}" for i, f in enumerate(findings)])
    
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
    return call_llm(messages, max_tokens=3000)

def deep_research(question: str, max_iterations: int = 5) -> str:
    findings = []
    websites_visited = 0
    iteration = 0
    
    while iteration < max_iterations and websites_visited < MAX_WEBSITES:
        iteration += 1
        
        existing_knowledge = "\n".join([f['analysis'] for f in findings[-3:]])
        queries = generate_queries(question, existing_knowledge)
        
        for query in queries:
            if websites_visited >= MAX_WEBSITES:
                break
            
            search_results = search_web(query, num_results=5)
            
            for result in search_results:
                if websites_visited >= MAX_WEBSITES:
                    break
                
                url = result['url']
                content = extract_content(url)
                websites_visited += 1
                
                if not content or len(content) < 100:
                    continue
                
                analysis = analyze_content(question, content, url)
                
                if "no relevant information" not in analysis.lower():
                    findings.append({
                        'source': url,
                        'title': result['title'],
                        'analysis': analysis
                    })
        
        assessment = assess_completeness(question, findings)
        
        if assessment.get('sufficient', False):
            break
    
    report = generate_final_report(question, findings)
    return report

if __name__ == "__main__":
    question = input("Enter your research question: ").strip()
    
    if not question:
        question = "What are the latest developments in open source LLMs in 2025?"
    
    report = deep_research(question, max_iterations=5)
    
    print(report)
    
    with open("research_report.md", "w") as f:
        f.write(f"# Research Report\n\n**Question:** {question}\n\n---\n\n{report}")