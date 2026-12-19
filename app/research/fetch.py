"""Safe, cached HTTP fetching for visual research.

* Every URL and every redirect hop passes check_public_url (no internal targets).
* Bodies are streamed and capped (pages 3 MB, images only probed), with timeouts.
* Pages are cached in memory for an hour: knowledge-base sources are a fixed set of
  ~150 articles, so the same page is fetched once, not on every review.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import re
import struct
import threading
import time
from urllib.parse import urljoin

import httpx

from app.security import check_public_url

PAGE_LIMIT_BYTES = 3 * 1024 * 1024
PAGE_TIMEOUT = httpx.Timeout(15.0, connect=5.0)
IMAGE_TIMEOUT = httpx.Timeout(8.0, connect=4.0)
MAX_REDIRECTS = 4
CACHE_TTL_SECONDS = 3600
USER_AGENT = "ProductDesignCopilot/2.0 (+visual UX research)"


@dataclass
class Page:
    url: str              # the URL the caller asked for
    final_url: str        # after redirects; base for relative links
    ok: bool
    status: int | None
    html: str = ""
    error: str = ""


class TTLCache:
    def __init__(self, ttl, max_items=512):
        self.ttl, self.max_items = ttl, max_items
        self._data: dict = {}
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            item = self._data.get(key)
            if item and time.monotonic() - item[0] < self.ttl:
                return item[1]
            self._data.pop(key, None)
            return None

    def put(self, key, value):
        with self._lock:
            if len(self._data) >= self.max_items:
                oldest = min(self._data, key=lambda k: self._data[k][0])
                self._data.pop(oldest, None)
            self._data[key] = (time.monotonic(), value)

    def clear(self):
        with self._lock:
            self._data.clear()


PAGE_CACHE = TTLCache(CACHE_TTL_SECONDS)


def _request(client, method, url, *, headers=None, use_allowlist=True):
    """Follow redirects manually so each hop is checked; returns an open response."""
    for _ in range(MAX_REDIRECTS + 1):
        safe, reason = check_public_url(url, use_allowlist=use_allowlist)
        if reason:
            raise ValueError(f"blocked URL ({reason})")
        response = client.send(client.build_request(method, safe, headers=headers), stream=True)
        if response.is_redirect and response.headers.get("location"):
            response.close()
            url = urljoin(safe, response.headers["location"])
            continue
        return safe, response
    raise ValueError("too many redirects")


def fetch_page(url, client=None):
    cached = PAGE_CACHE.get(url)
    if cached is not None:
        return cached
    own = client is None
    client = client or httpx.Client(timeout=PAGE_TIMEOUT, headers={"User-Agent": USER_AGENT})
    try:
        final_url, response = _request(client, "GET", url)
        try:
            content_type = response.headers.get("content-type", "")
            if not response.is_success:
                page = Page(url, final_url, False, response.status_code, error=f"HTTP {response.status_code}")
            elif "html" not in content_type.lower():
                page = Page(url, final_url, False, response.status_code, error="not an HTML page")
            else:
                chunks, size = [], 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > PAGE_LIMIT_BYTES:
                        break
                    chunks.append(chunk)
                html = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
                page = Page(url, final_url, True, response.status_code, html=html)
        finally:
            response.close()
    except (httpx.HTTPError, ValueError) as exc:
        page = Page(url, url, False, None, error=type(exc).__name__)
    finally:
        if own:
            client.close()
    if page.ok or (page.status and page.status < 500):
        PAGE_CACHE.put(url, page)   # do not cache transient failures
    return page


def fetch_pages(urls):
    """Fetch several pages in parallel, preserving order."""
    if not urls:
        return []
    with httpx.Client(timeout=PAGE_TIMEOUT, headers={"User-Agent": USER_AGENT}) as client, \
            ThreadPoolExecutor(max_workers=min(6, len(urls))) as pool:
        return list(pool.map(lambda u: fetch_page(u, client), urls))


IMAGE_CACHE = TTLCache(CACHE_TTL_SECONDS, max_items=2048)
IMAGE_PROBE_BYTES = 65536     # enough to reach a JPEG frame header behind EXIF data
MIN_EXAMPLE_SIDE = 280        # longest side, px: smaller images are icons, not examples


def _svg_size(head):
    text = head[:4096].decode("utf-8", errors="ignore")
    tag = re.search(r"<svg\b[^>]*>", text, re.IGNORECASE | re.DOTALL)
    if not tag:
        return None
    attrs = tag.group(0)
    w = re.search(r'\swidth\s*=\s*["\']\s*([\d.]+)\s*(?:px)?\s*["\']', attrs)
    h = re.search(r'\sheight\s*=\s*["\']\s*([\d.]+)\s*(?:px)?\s*["\']', attrs)
    if w and h:
        return int(float(w.group(1))), int(float(h.group(1)))
    box = re.search(r'viewBox\s*=\s*["\']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', attrs)
    return (int(float(box.group(1))), int(float(box.group(2)))) if box else None


def image_size(head):
    """(width, height) from the first bytes of a PNG, GIF, WebP, JPEG or SVG; None when
    the header is not reached or not recognised. No image library: headers only."""
    if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
        return struct.unpack(">II", head[16:24])
    if head[:6] in (b"GIF87a", b"GIF89a") and len(head) >= 10:
        return struct.unpack("<HH", head[6:10])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP" and len(head) >= 30:
        chunk = head[12:16]
        if chunk == b"VP8X":
            return (int.from_bytes(head[24:27], "little") + 1, int.from_bytes(head[27:30], "little") + 1)
        if chunk == b"VP8 ":
            w, h = struct.unpack("<HH", head[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if chunk == b"VP8L":
            bits = int.from_bytes(head[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        return None
    if head[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return w, h
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            i += 2 + int.from_bytes(head[i + 2:i + 4], "big")
        return None
    return _svg_size(head)


def image_available(url, client=None):
    """True when the URL answers with an image big enough to be a visual example.

    Reads at most IMAGE_PROBE_BYTES and takes the dimensions from the file header;
    icons and thumbnails (longest side under MIN_EXAMPLE_SIDE) are rejected. An image
    whose size cannot be read is accepted."""
    cached = IMAGE_CACHE.get(url)
    if cached is not None:
        return cached
    own = client is None
    client = client or httpx.Client(timeout=IMAGE_TIMEOUT, headers={"User-Agent": USER_AGENT})
    ok = False
    try:
        _, response = _request(client, "GET", url,
                               headers={"Range": f"bytes=0-{IMAGE_PROBE_BYTES - 1}"},
                               use_allowlist=False)
        try:
            ok = (response.status_code in (200, 206)
                  and response.headers.get("content-type", "").lower().startswith("image/"))
            if ok:
                head = b""
                for chunk in response.iter_bytes():
                    head += chunk
                    if len(head) >= IMAGE_PROBE_BYTES or image_size(head):
                        break
                size = image_size(head[:IMAGE_PROBE_BYTES])
                ok = size is None or max(size) >= MIN_EXAMPLE_SIDE
        finally:
            response.close()
    except (httpx.HTTPError, ValueError):
        ok = False
    finally:
        if own:
            client.close()
    IMAGE_CACHE.put(url, ok)
    return ok


def images_available(urls):
    if not urls:
        return []
    with httpx.Client(timeout=IMAGE_TIMEOUT, headers={"User-Agent": USER_AGENT}) as client, \
            ThreadPoolExecutor(max_workers=min(8, len(urls))) as pool:
        return list(pool.map(lambda u: image_available(u, client), urls))
