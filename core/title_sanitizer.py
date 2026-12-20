"""
Title Sanitizer Module
======================
Cleans raw media titles from yt-dlp, specifically solving:
  - Facebook reaction/view count prefixes (e.g. '1.5K views · 326 reactions | ')
  - HTML entity escaping (e.g. &#039; -> ', &amp; -> &)
  - Windows illegal filename characters
  - Maximizing title character length (up to 200 chars)
"""

import html
import re


# Separators commonly found between Facebook metric chunks / before the real title.
_SEP_CLASS = r"[\s\|·•∙⋅·｜¦~_\-,;:!]+"

# Pattern that matches Facebook-style metric prefixes:
#   "82K views · 4.7K reactions ｜ "
#   "1.5K views · 326 reactions _ "
#   "12M views | "
#   "500 reactions, 12 comments - "
_FB_METRICS_PREFIX = re.compile(
    r'^(?:'
    r'(?:\d+(?:[.,]\d+)?\s*[KMBkmb]?\+?\s*'
    r'(?:views?|reactions?|comments?|shares?|likes?|plays?|followers?|watchers?)'
    r'(?:' + _SEP_CLASS + r')?)'
    r')+',
    re.IGNORECASE,
)

# Pattern for Facebook/Watch branding wrappers
_FB_BRAND_PREFIX = re.compile(
    r'^(?:(?:Facebook|Watch|Reels?|Meta)\s*[\|·•｜¦\-–—_:]+\s*)+',
    re.IGNORECASE,
)
_FB_BRAND_SUFFIX = re.compile(
    r'\s*[\|·•｜¦\-–—_:]+\s*(?:Facebook|Watch|Reels?|Meta)\s*$',
    re.IGNORECASE,
)

# Windows illegal filename characters
_ILLEGAL_CHARS = re.compile(r'[<>"|?*]')


def sanitize_title(raw_title: str, max_chars: int = 200) -> str:
    """
    Clean a raw media title for use as a filename.

    Steps:
        1. Decode HTML entities (&#039; -> ')
        2. Strip Facebook metric prefixes (views, reactions, etc.)
        3. Strip Facebook branding prefixes/suffixes
        4. Remove Windows-illegal filename characters
        5. Collapse whitespace and trim
        6. Truncate to max_chars (respecting word boundaries when possible)

    Returns a clean, filesystem-safe title string.
    """
    if not raw_title or not raw_title.strip():
        return "Untitled_Video"

    title = raw_title.strip()

    # 1. Decode HTML entities
    title = html.unescape(title)
    # Second pass for double-encoded entities like &amp;#039;
    title = html.unescape(title)

    # 2. Strip Facebook metric prefix (loop in case of layered patterns)
    for _ in range(3):
        cleaned = _FB_METRICS_PREFIX.sub('', title).strip()
        if cleaned == title:
            break
        title = cleaned

    # 3. Strip Facebook branding
    title = _FB_BRAND_PREFIX.sub('', title).strip()
    title = _FB_BRAND_SUFFIX.sub('', title).strip()

    # Remove leftover leading separators left behind after metric stripping.
    title = re.sub(r'^[\s\|·•∙⋅·｜¦~_\-,;:!]+', '', title).strip()

    # 4. Remove Windows-illegal chars and control chars
    title = _ILLEGAL_CHARS.sub('', title)
    title = re.sub(r'[\x00-\x1f\x7f]', '', title)

    # 5. Collapse whitespace, replace problematic chars
    title = re.sub(r'\s+', ' ', title).strip()
    # Replace colons and slashes (sometimes survive) with safe alternatives
    title = title.replace(':', ' -').replace('/', '-').replace('\\', '-')

    # 6. Remove leading/trailing dots/spaces/separators (Windows doesn't allow / junk)
    title = title.strip('. ')
    title = re.sub(r'^[\s\|·•∙⋅·｜¦~_\-,;:!]+', '', title).strip()
    title = re.sub(r'[\s\|·•∙⋅·｜¦~_\-,;:!]+$', '', title).strip()
    title = title.strip('. ')

    # 7. Truncate to max_chars
    if len(title) > max_chars:
        # Try to cut at a word boundary
        truncated = title[:max_chars]
        last_space = truncated.rfind(' ')
        if last_space > max_chars * 0.6:
            truncated = truncated[:last_space]
        title = truncated.rstrip('. ')

    if not title:
        return "Untitled_Video"

    return title
