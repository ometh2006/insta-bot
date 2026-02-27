"""
utils/validators.py — Instagram URL validation.
"""

import re
from urllib.parse import urlparse

# All known Instagram content URL patterns
INSTAGRAM_PATTERNS = [
    r"https?://(www\.)?instagram\.com/p/[\w\-]+",           # Post
    r"https?://(www\.)?instagram\.com/reel/[\w\-]+",        # Reel
    r"https?://(www\.)?instagram\.com/reels/[\w\-]+",       # Reels
    r"https?://(www\.)?instagram\.com/tv/[\w\-]+",          # IGTV
    r"https?://(www\.)?instagram\.com/stories/[\w.]+/\d+",  # Story
    r"https?://instagr\.am/p/[\w\-]+",                      # Short link
]

_COMPILED = [re.compile(p, re.IGNORECASE) for p in INSTAGRAM_PATTERNS]


def is_instagram_url(text: str) -> bool:
    text = text.strip()
    for pattern in _COMPILED:
        if pattern.match(text):
            return True
    try:
        parsed = urlparse(text)
        host = parsed.netloc.lower()
        return "instagram.com" in host or "instagr.am" in host
    except Exception:
        return False


def extract_url(text: str) -> str | None:
    raw_urls = re.findall(r"https?://\S+", text)
    for url in raw_urls:
        url = url.rstrip(".,;!?)")
        if is_instagram_url(url):
            return url
    return None


def sanitize_filename(name: str, max_len: int = 60) -> str:
    safe = re.sub(r"[^\w\s\-.]", "_", name)
    safe = re.sub(r"\s+", "_", safe)
    safe = safe[:max_len].strip("_")
    return safe or "instagram_video"
