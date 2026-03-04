#!/usr/bin/env python3
"""
Experiment: Compare text extraction approaches for web pages.

Focus: finding image URLs, table data, and structured content that
readability+markdownify currently misses.
"""

import httpx
import re
import sys
import json
from urllib.parse import urljoin

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

URLS = [
    "https://commons.wikimedia.org/wiki/File:Martin_Pfister_(2026).jpg",
    "https://www.admin.ch/gov/en/start/federal-council/photographs-and-speeches-of-the-federal-council/official-federal-council-photographs.html",
    "https://www.edi.admin.ch/en/portrait-photos-elisabeth-baume-schneider",
]


def fetch(url: str) -> str:
    """Fetch raw HTML."""
    resp = httpx.get(url, follow_redirects=True, timeout=20,
                     headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return resp.text


# ─── Method 1: Current approach (readability + markdownify) ───

def extract_readability(html: str, url: str) -> str:
    from readability import Document
    from markdownify import markdownify
    doc = Document(html)
    title = doc.title()
    content_html = doc.summary()
    md = markdownify(content_html, strip=["script", "style"])
    # Resolve relative URLs
    def resolve(m):
        img_url = m.group(2)
        if img_url.startswith(("http://", "https://", "data:")):
            return m.group(0)
        return f"![{m.group(1)}]({urljoin(url, img_url)})"
    md = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', resolve, md)
    md = re.sub(r'\n{3,}', '\n\n', md).strip()
    return f"# {title}\n\n{md}" if title else md


# ─── Method 2: BeautifulSoup direct extraction ───

def extract_bs4(html: str, url: str) -> str:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")

    # Remove script/style/nav
    for tag in soup.find_all(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    parts = []
    title_tag = soup.find("title")
    if title_tag:
        parts.append(f"# {title_tag.get_text(strip=True)}")

    # Extract all images with src
    images = []
    for img in soup.find_all("img"):
        src = img.get("src", "")
        if not src or src.startswith("data:image/gif"):  # skip tiny placeholders
            continue
        if not src.startswith(("http://", "https://")):
            src = urljoin(url, src)
        alt = img.get("alt", "")
        images.append(f"![{alt}]({src})")

    if images:
        parts.append("\n## Images found\n")
        parts.extend(images)

    # Extract tables
    tables = []
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = []
            for td in tr.find_all(["td", "th"]):
                # Check for images inside cells
                cell_imgs = []
                for img in td.find_all("img"):
                    src = img.get("src", "")
                    if src and not src.startswith("data:image/gif"):
                        if not src.startswith(("http://", "https://")):
                            src = urljoin(url, src)
                        cell_imgs.append(src)
                text = td.get_text(separator=" ", strip=True)
                if cell_imgs:
                    text += " " + " ".join(f"[img]({s})" for s in cell_imgs)
                cells.append(text)
            if cells:
                rows.append(" | ".join(cells))
        if rows:
            tables.append("\n".join(rows))

    if tables:
        parts.append("\n## Tables found\n")
        for i, t in enumerate(tables):
            parts.append(f"### Table {i+1}\n{t}")

    # Main text content
    main = soup.find("main") or soup.find(id="content") or soup.find(class_="mw-body-content") or soup.body
    if main:
        text = main.get_text(separator="\n", strip=True)
        text = re.sub(r'\n{3,}', '\n\n', text).strip()
        # Truncate if huge
        if len(text) > 5000:
            text = text[:5000] + "\n...[truncated]"
        parts.append(f"\n## Page text\n{text}")

    return "\n\n".join(parts)


# ─── Method 3: Trafilatura ───

def extract_trafilatura(html: str, url: str) -> str:
    try:
        import trafilatura
    except ImportError:
        return "[trafilatura not installed]"
    result = trafilatura.extract(html, include_images=True, include_tables=True,
                                  include_links=True, output_format="txt",
                                  url=url)
    return result or "[trafilatura returned nothing]"


# ─── Method 4: Stripped HTML (keep structure, remove noise) ───

def extract_stripped_html(html: str, url: str) -> str:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")

    # Remove scripts, styles, SVGs, hidden elements
    for tag in soup.find_all(["script", "style", "svg", "noscript", "iframe"]):
        tag.decompose()

    # Remove all attributes except key ones
    keep_attrs = {"href", "src", "alt", "title", "class", "id", "data-file-width",
                  "data-file-height", "data-src", "srcset", "width", "height"}
    for tag in soup.find_all(True):
        attrs = dict(tag.attrs)
        for attr in attrs:
            if attr not in keep_attrs:
                del tag[attr]

    # Focus on main content area if available
    main = (soup.find("main") or soup.find(id="content") or
            soup.find(class_="mw-body-content") or soup.find(id="mw-content-text") or
            soup.body)

    if main:
        result = main.prettify()
    else:
        result = soup.prettify()

    # Collapse whitespace
    result = re.sub(r'\n\s*\n', '\n', result)

    # Truncate
    if len(result) > 15000:
        result = result[:15000] + "\n<!-- truncated -->"

    return result


# ─── Method 5: Focused image/media extraction ───

def extract_media_focused(html: str, url: str) -> str:
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")

    parts = []

    # 1. OG/meta images
    meta_images = []
    for meta in soup.find_all("meta"):
        prop = meta.get("property", "") or meta.get("name", "")
        content = meta.get("content", "")
        if ("image" in prop.lower() or "thumbnail" in prop.lower()) and content:
            if not content.startswith(("http://", "https://")):
                content = urljoin(url, content)
            meta_images.append(f"  - {prop}: {content}")
    if meta_images:
        parts.append("## Meta/OG images\n" + "\n".join(meta_images))

    # 2. All <img> tags with details
    img_entries = []
    for img in soup.find_all("img"):
        src = img.get("src", "")
        data_src = img.get("data-src", "")
        srcset = img.get("srcset", "")
        alt = img.get("alt", "")
        width = img.get("width", "")
        height = img.get("height", "")
        data_w = img.get("data-file-width", "")
        data_h = img.get("data-file-height", "")

        actual_src = data_src or src
        if not actual_src or actual_src.startswith("data:image/gif"):
            continue
        if not actual_src.startswith(("http://", "https://")):
            actual_src = urljoin(url, actual_src)

        entry = f"  - {actual_src}"
        details = []
        if alt:
            details.append(f"alt=\"{alt}\"")
        if width and height:
            details.append(f"{width}x{height}")
        if data_w and data_h:
            details.append(f"original: {data_w}x{data_h}")
        if srcset:
            # Parse srcset for higher-res versions
            srcset_urls = []
            for part in srcset.split(","):
                part = part.strip()
                if part:
                    srcset_url = part.split()[0]
                    if not srcset_url.startswith(("http://", "https://")):
                        srcset_url = urljoin(url, srcset_url)
                    srcset_urls.append(srcset_url)
            if srcset_urls:
                details.append(f"srcset: {', '.join(srcset_urls[:3])}")
        if details:
            entry += f" ({'; '.join(details)})"
        img_entries.append(entry)

    if img_entries:
        parts.append(f"## Images ({len(img_entries)})\n" + "\n".join(img_entries))

    # 3. Links that look like image/file downloads
    file_links = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        text = a.get_text(strip=True)
        if re.search(r'\.(jpg|jpeg|png|gif|svg|webp|tiff|bmp|pdf)\b', href, re.I):
            if not href.startswith(("http://", "https://")):
                href = urljoin(url, href)
            file_links.append(f"  - [{text or 'link'}]({href})")

    if file_links:
        parts.append(f"## File/image links ({len(file_links)})\n" + "\n".join(file_links[:30]))

    # 4. <figure> / <figcaption> elements
    figures = []
    for fig in soup.find_all("figure"):
        caption = fig.find("figcaption")
        cap_text = caption.get_text(strip=True) if caption else ""
        fig_img = fig.find("img")
        fig_src = ""
        if fig_img:
            fig_src = fig_img.get("data-src") or fig_img.get("src") or ""
            if fig_src and not fig_src.startswith(("http://", "https://")):
                fig_src = urljoin(url, fig_src)
        if fig_src or cap_text:
            figures.append(f"  - {cap_text}: {fig_src}" if cap_text else f"  - {fig_src}")

    if figures:
        parts.append(f"## Figures ({len(figures)})\n" + "\n".join(figures))

    return "\n\n".join(parts) if parts else "[No media found]"


# ─── Runner ───

METHODS = {
    "readability": extract_readability,
    "bs4": extract_bs4,
    "trafilatura": extract_trafilatura,
    "stripped_html": extract_stripped_html,
    "media_focused": extract_media_focused,
}


def run_experiment(urls=None, methods=None):
    urls = urls or URLS
    methods = methods or list(METHODS.keys())

    results = {}
    for url in urls:
        print(f"\n{'='*80}")
        print(f"URL: {url}")
        print(f"{'='*80}")
        html = fetch(url)
        print(f"  HTML size: {len(html)} chars")

        results[url] = {}
        for method_name in methods:
            fn = METHODS[method_name]
            try:
                output = fn(html, url)
            except Exception as e:
                output = f"[ERROR: {e}]"

            results[url][method_name] = output
            preview = output[:300].replace('\n', '\\n') if output else "[empty]"
            print(f"\n  --- {method_name} ({len(output)} chars) ---")
            print(f"  {preview}...")

    return results


def save_results(results: dict, path: str = "experiment/results.json"):
    """Save full results for analysis."""
    with open(path, "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\nFull results saved to {path}")


if __name__ == "__main__":
    methods = sys.argv[1:] if len(sys.argv) > 1 else None
    results = run_experiment(methods=methods)
    save_results(results)
