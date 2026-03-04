# Text Extraction Experiment Log

## Round 1: Comparing 5 extraction methods

**Date**: 2026-03-04
**Test URLs**:
1. Wikimedia Commons file page (image metadata page)
2. admin.ch Federal Council photo gallery
3. edi.admin.ch portrait photos page

### Methods tested

| Method | Description |
|--------|-------------|
| readability | Current approach: readability-lxml + markdownify |
| bs4 | BeautifulSoup: extract images, tables, then body text |
| trafilatura | Dedicated content extraction library |
| stripped_html | Cleaned HTML preserving structure |
| media_focused | Targeted extraction of images, meta tags, figures, file links |

### Results summary

#### URL 1: Wikimedia Commons (Martin Pfister photo page)

| Method | Output size | Found main image? | Found metadata table? | Found full-res link? |
|--------|-------------|--------------------|-----------------------|----------------------|
| readability | **103 chars** | NO | NO | NO |
| bs4 | 11,462 chars | YES | YES (with img links in cells) | YES (via file links) |
| trafilatura | 4,391 chars | YES | Partial (as text) | YES (inline links) |
| stripped_html | 15,019 chars | YES (in HTML) | YES (in HTML) | YES |
| media_focused | 6,761 chars | YES + og:image + srcset variants | N/A | YES |

**Verdict**: readability is catastrophically bad here — returns essentially nothing. The page's main content is structured (metadata table, file info) which readability strips away. `media_focused` and `bs4` are best for this kind of page.

#### URL 2: admin.ch Federal Council photographs gallery

| Method | Output size | Found photo URLs? | Found names/captions? | Useful? |
|--------|-------------|--------------------|-----------------------|---------|
| readability | 559 chars | NO images | YES (text captions) | Partial |
| bs4 | 29,505 chars | YES (89 images) | YES | YES |
| trafilatura | 496 chars | NO | YES (text only) | Minimal |
| stripped_html | 15,019 chars | YES (in HTML) | YES | YES but noisy |
| media_focused | 38,503 chars | YES (89 images with full URLs) | Via alt text | YES |

**Verdict**: readability and trafilatura both miss ALL images. This is a photo gallery page — missing the images means missing the entire point. `media_focused` finds all 89 images with URLs, srcset variants, and alt text. `bs4` also good.

#### URL 3: edi.admin.ch portrait photos

| Method | Output size | Found portrait URLs? | Found bio text? | Useful? |
|--------|-------------|----------------------|-----------------|---------|
| readability | 190 chars | NO | Partial (1 sentence) | Poor |
| bs4 | 3,363 chars | YES (imgix URLs) | YES | Good |
| trafilatura | 1,216 chars | YES (1 image) | YES | Decent |
| stripped_html | 13,784 chars | YES (in HTML) | YES | Noisy |
| media_focused | 3,416 chars | YES (all portrait variants) | NO (images only) | Good for images |

**Verdict**: readability returns almost nothing again. The page uses modern JS-rendered content with imgix CDN images. `bs4` and `media_focused` find the actual portrait image URLs.

### Key findings

1. **readability is the wrong tool for image/media-heavy pages**: It's designed for article text extraction and aggressively strips structured content, tables, image metadata, and gallery elements.

2. **trafilatura is better but still misses images on gallery/media pages**: It finds some images (Wikimedia, edi.admin.ch) but misses most on the admin.ch gallery page. Good for article text + some images.

3. **media_focused extraction is best for finding images**: Catches og:image meta tags, all `<img>` elements with srcset/data-src, file download links, and figures with captions.

4. **bs4 with explicit image/table handling works well as general-purpose**: Finds images, tables with embedded images, and body text.

5. **stripped_html is useful as a fallback/debug tool**: When nothing else works, seeing the actual HTML structure (cleaned) can help the agent understand what's on the page.

### Recommendation for Round 2

Build a **hybrid extractor** that:
1. Uses trafilatura for main text content (better than readability)
2. Always extracts images via BeautifulSoup (og:image, `<img>`, srcset, data-src, figures)
3. Always extracts tables via BeautifulSoup (with images inside cells resolved)
4. Adds an optional `mode="html"` parameter to return stripped HTML
5. Combines text + images + tables into a single coherent output

----

## Round 2: Hybrid extractor (extract_v2.py)

**Date**: 2026-03-04

### Approach

Combined trafilatura (text) + BeautifulSoup (images, tables, file links) with deduplication:
- trafilatura extracts main text content with inline images and links
- BS4 supplements with images NOT already in trafilatura's output
- og:image meta tags added only if not already mentioned
- Tables extracted with images inside cells resolved to absolute URLs
- File download links (jpg, png, pdf, etc.) added only if not already mentioned
- Image deduplication: resolution variants (e.g., `/282.1000/file.png` vs `/1024.2000/file.png`) collapsed, keeping highest-res
- Optional `mode="html"` returns stripped HTML (capped at 30k chars)

### Results comparison: Current vs Hybrid

| URL | Current (readability) | Hybrid text | Improvement |
|-----|----------------------|-------------|-------------|
| Wikimedia Commons | 103 chars (no images, no tables) | 14,193 chars (images, tables, links) | **138x more content** |
| admin.ch gallery | 559 chars (text only, no images) | 27,279 chars (text + 49 gallery images) | **49x more content** |
| edi.admin.ch portrait | 190 chars (1 sentence bio) | 5,141 chars (bio + all portrait URLs) | **27x more content** |

### What the hybrid extractor now captures that readability missed

1. **Wikimedia Commons**: Full image URL with resolution variants, metadata table (author, date, source, license), related file links, og:image for social preview
2. **admin.ch gallery**: All 49 Federal Council group photos (1993-2026) with alt text and full image URLs, text captions
3. **edi.admin.ch**: All portrait photo variants from imgix CDN, biography text, copyright info

### Design decisions

- **Dedup against trafilatura output**: Only add BS4-found images/links that aren't already in the trafilatura text. This avoids double-listing when trafilatura already captures them (like on edi.admin.ch).
- **No icon filtering by size**: Filtering by URL patterns (`/icon`, `/logo`, etc.) rather than pixel dimensions since many legitimate images don't have width/height attributes.
- **HTML mode capped at 30k**: Useful for debugging but can get very large on complex pages.
- **trafilatura fallback to readability**: If trafilatura isn't installed, falls back to the current readability approach.

### Implementation plan for `backend/tools.py`

To integrate into the actual tool:
1. Add `trafilatura` + `beautifulsoup4` as dependencies (bs4 already available)
2. Replace `_fetch_and_parse_url()` with the hybrid extractor logic
3. Add `mode` parameter to `read_url` tool definition (`"text"` default, `"html"` option)
4. Keep chunking logic as-is (it works on the output string regardless)

### New dependency

- `trafilatura` (already in env312, needs to be added to pyproject.toml)
