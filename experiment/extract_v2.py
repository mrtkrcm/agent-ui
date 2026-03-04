#!/usr/bin/env python3
"""
Round 2: Hybrid extraction approach.

Combines:
- trafilatura for main text (better than readability)
- BeautifulSoup for images, tables, and structured data
- Optional stripped HTML mode
"""

import httpx
import re
import sys
import json
from urllib.parse import urljoin
from typing import Optional

USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

URLS = [
    "https://commons.wikimedia.org/wiki/File:Martin_Pfister_(2026).jpg",
    "https://www.admin.ch/gov/en/start/federal-council/photographs-and-speeches-of-the-federal-council/official-federal-council-photographs.html",
    "https://www.edi.admin.ch/en/portrait-photos-elisabeth-baume-schneider",
]


def fetch(url: str) -> str:
    resp = httpx.get(url, follow_redirects=True, timeout=20,
                     headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    return resp.text


def _resolve_url(src: str, base_url: str) -> str:
    if not src or src.startswith("data:"):
        return ""
    if src.startswith(("http://", "https://")):
        return src
    return urljoin(base_url, src)


def _image_base_key(src: str) -> str:
    """Extract a base key for deduplication: strip resolution prefixes like /282.1000/ or /1024.2000/."""
    # Pattern: .../NUMBER.NUMBER/filename.ext -> just filename.ext
    deduped = re.sub(r'/\d+\.\d+/([^/]+)$', r'/\1', src)
    # Also strip query params and thumb size prefixes
    deduped = re.sub(r'\?.*$', '', deduped)
    deduped = re.sub(r'/\d+px-', '/', deduped)
    return deduped


def _extract_images(soup, url: str, limit: int = 50) -> list[dict]:
    """Extract all meaningful images from the page, deduplicating resolution variants."""
    raw_images = []
    seen_srcs = set()

    for img in soup.find_all("img"):
        src = img.get("data-src") or img.get("src") or ""
        src = _resolve_url(src, url)
        if not src or src in seen_srcs:
            continue
        # Skip tiny tracking pixels and data URIs
        width = img.get("width", "")
        height = img.get("height", "")
        if width and height:
            try:
                if int(width) <= 1 or int(height) <= 1:
                    continue
            except ValueError:
                pass

        seen_srcs.add(src)
        entry = {"src": src, "alt": img.get("alt", "")}
        # Get higher-res versions from srcset
        srcset = img.get("srcset", "")
        if srcset:
            srcset_urls = []
            for part in srcset.split(","):
                part = part.strip()
                if part:
                    srcset_url = part.split()[0]
                    resolved = _resolve_url(srcset_url, url)
                    if resolved and resolved not in seen_srcs:
                        srcset_urls.append(resolved)
            if srcset_urls:
                entry["srcset"] = srcset_urls

        # Original dimensions from data attributes
        data_w = img.get("data-file-width", "")
        data_h = img.get("data-file-height", "")
        if data_w and data_h:
            entry["original_size"] = f"{data_w}x{data_h}"

        raw_images.append(entry)

    # Deduplicate: group by base key, keep the one with longest URL (usually highest res)
    by_key = {}
    for img in raw_images:
        key = _image_base_key(img["src"])
        if key not in by_key or len(img["src"]) > len(by_key[key]["src"]):
            # Preserve alt text from any variant that has it
            if key in by_key and not img["alt"] and by_key[key]["alt"]:
                img["alt"] = by_key[key]["alt"]
            by_key[key] = img

    images = list(by_key.values())
    return images[:limit]


def _extract_meta_images(soup, url: str) -> list[dict]:
    """Extract og:image and other meta image tags."""
    meta_images = []
    seen = set()
    for meta in soup.find_all("meta"):
        prop = meta.get("property", "") or meta.get("name", "")
        content = meta.get("content", "")
        if not content:
            continue
        # Only match actual image URLs, not dimensions
        if ("image" in prop.lower() or "thumbnail" in prop.lower()):
            if any(content.startswith(p) for p in ("http://", "https://", "/")):
                resolved = _resolve_url(content, url)
                if resolved and resolved not in seen:
                    seen.add(resolved)
                    meta_images.append({"property": prop, "url": resolved})
    return meta_images


def _extract_tables(soup, url: str, limit: int = 10) -> list[list[list[str]]]:
    """Extract tables as list of rows of cells. Images in cells become markdown links."""
    tables = []
    for table in soup.find_all("table"):
        rows = []
        for tr in table.find_all("tr"):
            cells = []
            for td in tr.find_all(["td", "th"]):
                # Get text
                text = td.get_text(separator=" ", strip=True)
                # Check for images inside cells
                for img in td.find_all("img"):
                    src = img.get("data-src") or img.get("src") or ""
                    src = _resolve_url(src, url)
                    if src:
                        alt = img.get("alt", "image")
                        text += f" ![{alt}]({src})"
                # Check for links
                for a in td.find_all("a", href=True):
                    href = _resolve_url(a["href"], url)
                    if href and href not in text:
                        link_text = a.get_text(strip=True)
                        if link_text and link_text not in text:
                            text += f" [{link_text}]({href})"
                cells.append(text.strip())
            if cells and any(c for c in cells):
                rows.append(cells)
        if rows:
            tables.append(rows)
        if len(tables) >= limit:
            break
    return tables


def _extract_figures(soup, url: str) -> list[dict]:
    """Extract figure elements with their captions."""
    figures = []
    for fig in soup.find_all("figure"):
        caption = fig.find("figcaption")
        cap_text = caption.get_text(strip=True) if caption else ""
        fig_img = fig.find("img")
        src = ""
        alt = ""
        if fig_img:
            src = fig_img.get("data-src") or fig_img.get("src") or ""
            src = _resolve_url(src, url)
            alt = fig_img.get("alt", "")
        if src or cap_text:
            figures.append({"src": src, "alt": alt, "caption": cap_text})
    return figures


def _extract_file_links(soup, url: str, limit: int = 30) -> list[dict]:
    """Extract links to downloadable image/media files."""
    file_links = []
    seen = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if re.search(r'\.(jpg|jpeg|png|gif|svg|webp|tiff|bmp|pdf)\b', href, re.I):
            resolved = _resolve_url(href, url)
            if resolved and resolved not in seen:
                seen.add(resolved)
                text = a.get_text(strip=True)
                file_links.append({"url": resolved, "text": text or "download"})
                if len(file_links) >= limit:
                    break
    return file_links


def _tables_to_markdown(tables: list) -> str:
    parts = []
    for i, table in enumerate(tables):
        if not table:
            continue
        # Determine column count
        max_cols = max(len(row) for row in table)
        lines = []
        for j, row in enumerate(table):
            # Pad row to max_cols
            padded = row + [""] * (max_cols - len(row))
            line = "| " + " | ".join(padded) + " |"
            lines.append(line)
            if j == 0:
                lines.append("| " + " | ".join(["---"] * max_cols) + " |")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def _images_to_markdown(images: list, label: str = "Images") -> str:
    if not images:
        return ""
    lines = [f"## {label} ({len(images)})"]
    for img in images:
        line = f"- ![{img.get('alt', '')}]({img['src']})"
        extras = []
        if img.get("original_size"):
            extras.append(f"original: {img['original_size']}")
        if img.get("srcset"):
            extras.append(f"hi-res: {img['srcset'][0]}")
        if extras:
            line += f"  ({'; '.join(extras)})"
        lines.append(line)
    return "\n".join(lines)


# ─── Main hybrid extractor ───

def extract_hybrid(html: str, url: str, mode: str = "text") -> str:
    """
    Hybrid extraction combining trafilatura text + BS4 structured data.

    mode:
      "text" - markdown with text, images, tables (default)
      "html" - stripped HTML preserving structure
    """
    from bs4 import BeautifulSoup

    if mode == "html":
        return _extract_html_mode(html, url)

    soup = BeautifulSoup(html, "html.parser")
    parts = []

    # Title
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""
    if title:
        parts.append(f"# {title}")

    # 1. Text content via trafilatura
    try:
        import trafilatura
        text = trafilatura.extract(html, include_images=True, include_tables=True,
                                    include_links=True, output_format="txt", url=url)
        if text and len(text.strip()) > 50:
            parts.append(text.strip())
    except ImportError:
        # Fallback: readability
        try:
            from readability import Document
            from markdownify import markdownify
            doc = Document(html)
            content_html = doc.summary()
            md = markdownify(content_html, strip=["script", "style"])
            md = re.sub(r'\n{3,}', '\n\n', md).strip()
            if md and len(md) > 50:
                parts.append(md)
        except ImportError:
            pass

    # Collect all text so far for dedup checking
    text_so_far = "\n".join(parts)

    # 2. Supplement: images not already in the extracted text
    #    This catches images that trafilatura/readability missed
    all_images = _extract_images(soup, url)
    meta_imgs = _extract_meta_images(soup, url)

    # Filter: skip site chrome, keep only images NOT already mentioned in text
    extra_images = []
    for img in all_images:
        src = img["src"]
        # Skip common site-chrome patterns
        if any(x in src.lower() for x in ["/icon", "/logo", "/favicon", "/badge",
                                            "/sprite", "tracking", "pixel"]):
            continue
        # Skip if already present in trafilatura output
        if src in text_so_far:
            continue
        extra_images.append(img)

    # Add og:image if not already in text (useful when readability/trafilatura miss it)
    extra_meta = [m for m in meta_imgs if m["url"] not in text_so_far]

    if extra_meta:
        lines = []
        for mi in extra_meta:
            lines.append(f"- {mi['property']}: {mi['url']}")
        parts.append("\n".join(lines))

    if extra_images:
        parts.append(_images_to_markdown(extra_images, "Additional images"))

    # 3. Figures with captions (only if not already captured)
    figures = _extract_figures(soup, url)
    extra_figures = [f for f in figures if f.get("src") and f["src"] not in text_so_far]
    if extra_figures:
        lines = [f"## Figures ({len(extra_figures)})"]
        for fig in extra_figures:
            caption = fig.get("caption", "")
            alt = fig.get("alt", "")
            src = fig.get("src", "")
            desc = caption or alt or "untitled"
            lines.append(f"- ![{desc}]({src})")
        parts.append("\n".join(lines))

    # 4. Tables
    tables = _extract_tables(soup, url)
    if tables:
        parts.append("## Tables")
        parts.append(_tables_to_markdown(tables))

    # 6. File download links (only if not already mentioned)
    all_text = "\n".join(parts)
    file_links = _extract_file_links(soup, url)
    extra_files = [fl for fl in file_links if fl["url"] not in all_text]
    if extra_files:
        lines = [f"## Downloadable files ({len(extra_files)})"]
        for fl in extra_files[:20]:
            lines.append(f"- [{fl['text']}]({fl['url']})")
        parts.append("\n".join(lines))

    result = "\n\n".join(parts)
    return result if result.strip() else "[No content extracted]"


def _extract_html_mode(html: str, url: str) -> str:
    """Return stripped-down HTML preserving structure."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")

    # Remove noise
    for tag in soup.find_all(["script", "style", "svg", "noscript", "iframe"]):
        tag.decompose()

    # Keep only useful attributes
    keep_attrs = {"href", "src", "alt", "title", "class", "id",
                  "data-src", "srcset", "width", "height", "role"}
    for tag in soup.find_all(True):
        if tag.attrs is None:
            continue
        attrs = dict(tag.attrs)
        for attr in attrs:
            if attr not in keep_attrs:
                del tag[attr]

    # Focus on main content
    main = (soup.find("main") or soup.find(id="content") or
            soup.find(class_="mw-body-content") or soup.find(id="mw-content-text") or
            soup.body)

    result = main.prettify() if main else soup.prettify()
    result = re.sub(r'\n\s*\n', '\n', result)
    # Truncate to reasonable size
    if len(result) > 30000:
        result = result[:30000] + "\n<!-- truncated at 30k chars -->"
    return result


# ─── Trafilatura only ───

def extract_trafilatura_only(html: str, url: str) -> str:
    """Pure trafilatura extraction — no BS4 supplement."""
    import trafilatura
    text = trafilatura.extract(html, include_images=True, include_tables=True,
                                include_links=True, output_format="txt", url=url)
    if not text or len(text.strip()) < 10:
        return "[trafilatura returned nothing]"
    # Add title if trafilatura didn't include it
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""
    if title and not text.startswith(title):
        return f"# {title}\n\n{text.strip()}"
    return text.strip()


# ─── Also compare with current method ───

def extract_current(html: str, url: str) -> str:
    """Current readability+markdownify approach for comparison."""
    from readability import Document
    from markdownify import markdownify
    doc = Document(html)
    title = doc.title()
    content_html = doc.summary()
    md = markdownify(content_html, strip=["script", "style"])
    def resolve(m):
        img_url = m.group(2)
        if img_url.startswith(("http://", "https://", "data:")):
            return m.group(0)
        return f"![{m.group(1)}]({urljoin(url, img_url)})"
    md = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', resolve, md)
    md = re.sub(r'\n{3,}', '\n\n', md).strip()
    return f"# {title}\n\n{md}" if title else md


# ─── Runner ───

def run():
    for url in URLS:
        print(f"\n{'='*80}")
        print(f"URL: {url}")
        print(f"{'='*80}")
        html = fetch(url)

        current = extract_current(html, url)
        traf_only = extract_trafilatura_only(html, url)
        hybrid = extract_hybrid(html, url, mode="text")
        hybrid_html = extract_hybrid(html, url, mode="html")

        print(f"\n--- CURRENT (readability) [{len(current)} chars] ---")
        print(current[:600])

        print(f"\n--- TRAFILATURA ONLY [{len(traf_only)} chars] ---")
        print(traf_only[:800])

        print(f"\n--- HYBRID text mode [{len(hybrid)} chars] ---")
        print(hybrid[:1200])

        print(f"\n--- HYBRID html mode [{len(hybrid_html)} chars] ---")
        print(hybrid_html[:600])

    # Save full outputs
    results = {}
    for url in URLS:
        html = fetch(url)
        results[url] = {
            "current": extract_current(html, url),
            "trafilatura_only": extract_trafilatura_only(html, url),
            "hybrid_text": extract_hybrid(html, url, mode="text"),
            "hybrid_html": extract_hybrid(html, url, mode="html"),
        }
    with open("experiment/results_v2.json", "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print("\nFull results saved to experiment/results_v2.json")


if __name__ == "__main__":
    run()
