"""Turn fetched article HTML into image candidates with the text that explains them.

A port of the n8n "Extract Visual Candidates" + "Normalize Candidates" code nodes,
rebuilt on the standard-library HTML parser instead of regular expressions over raw
markup, and covered by unit tests (tests/test_research.py).

For every <img> it records the resolved image URL (lazy-loading attributes and the
largest srcset entry win), alt text, the enclosing <figure>'s caption, the nearest
preceding heading, and up to ~500 characters of text before and after it. Images
inside <nav>, <header>, <footer>, <aside>, scripts and styles are ignored, as are
logos, avatars, tracking pixels, decorative or tiny images. When the page has an
<article> (or else a <main>), only images inside it are kept.

Deduplication collapses the same picture served at different sizes
(?w=640, -1024x768.png, @2x) into one candidate.
"""

from __future__ import annotations

from html.parser import HTMLParser
import re
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

SKIP_TAGS = {"script", "style", "nav", "header", "footer", "aside", "template"}
HEADINGS = {"h1", "h2", "h3", "h4"}
JUNK = re.compile(r"(?:logo|favicon|tracking|pixel|spacer|sprite|social[-_ ]|avatar|author[-_ ]|"
                  r"background|decorative|placeholder|newsletter|nav-callout|gravatar|badge|banner-ad)",
                  re.IGNORECASE)
SIZE_PARAMS = {"w", "h", "width", "height", "q", "quality", "auto", "fit", "format", "fm",
               "dpr", "crop", "resize", "size", "s", "fl", "ixlib"}
CONTEXT_CHARS = 500
WS = re.compile(r"\s+")


def _largest_from_srcset(srcset):
    best, best_size = None, -1.0
    for entry in (srcset or "").split(","):
        bits = entry.strip().split()
        if not bits:
            continue
        size = 1.0
        if len(bits) > 1:
            try:
                size = float(bits[1].rstrip("wx"))
            except ValueError:
                size = 1.0
        if size > best_size:
            best, best_size = bits[0], size
    return best


def _dimension(value):
    try:
        return float(str(value).strip().rstrip("px"))
    except (TypeError, ValueError):
        return 0.0


class _Extractor(HTMLParser):
    def __init__(self, base_url):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title = ""
        self._in_title = False
        self.skip = 0
        self.main = self.article = 0
        self.recent = ""              # rolling window of visible text
        self.heading, self._heading_buf, self._in_heading = "", [], False
        self.figures: list[dict] = []
        self._in_caption = 0
        self.picture_source = None
        self._in_picture = 0
        self.pending_after: list[dict] = []
        self.candidates: list[dict] = []

    # -- tags ----------------------------------------------------------- #
    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "base" and a.get("href"):
            self.base_url = urljoin(self.base_url, a["href"])
        if tag == "title":
            self._in_title = True
        if tag in SKIP_TAGS:
            self.skip += 1
            return
        if self.skip:
            return
        if tag == "main":
            self.main += 1
        elif tag == "article":
            self.article += 1
        elif tag in HEADINGS:
            self._in_heading, self._heading_buf = True, []
        elif tag == "figure":
            self.figures.append({"caption": [], "images": []})
        elif tag == "figcaption":
            self._in_caption += 1
        elif tag == "picture":
            self._in_picture += 1
            self.picture_source = None
        elif tag == "source" and self._in_picture and not self.picture_source:
            self.picture_source = a.get("srcset") or a.get("data-srcset")
        elif tag == "img":
            self._image(a)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in SKIP_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in SKIP_TAGS:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag == "main":
            self.main = max(0, self.main - 1)
        elif tag == "article":
            self.article = max(0, self.article - 1)
        elif tag in HEADINGS and self._in_heading:
            self._in_heading = False
            self.heading = WS.sub(" ", " ".join(self._heading_buf)).strip()[:200]
        elif tag == "figcaption":
            self._in_caption = max(0, self._in_caption - 1)
        elif tag == "figure" and self.figures:
            figure = self.figures.pop()
            caption = WS.sub(" ", " ".join(figure["caption"])).strip()[:400]
            for candidate in figure["images"]:
                candidate["caption"] = caption
        elif tag == "picture":
            self._in_picture = max(0, self._in_picture - 1)
            self.picture_source = None

    # -- text ----------------------------------------------------------- #
    def handle_data(self, data):
        if self._in_title and not self.title:
            self.title = WS.sub(" ", data).strip()
        if self.skip:
            return
        text = WS.sub(" ", data)
        if not text.strip():
            return
        if self._in_heading:
            self._heading_buf.append(text)
        if self._in_caption and self.figures:
            self.figures[-1]["caption"].append(text)
        self.recent = (self.recent + text)[-CONTEXT_CHARS:]
        still = []
        for candidate in self.pending_after:
            candidate["_after"] += text
            if len(candidate["_after"]) < CONTEXT_CHARS:
                still.append(candidate)
        self.pending_after = still

    # -- images --------------------------------------------------------- #
    def _image(self, a):
        srcset = a.get("data-srcset") or a.get("srcset") or self.picture_source
        raw = a.get("data-src") or a.get("data-lazy-src") or _largest_from_srcset(srcset) or a.get("src")
        if not raw or re.match(r"^\s*(?:data|javascript|blob|mailto):", raw, re.IGNORECASE):
            return
        url = urljoin(self.base_url, raw.strip()).split("#", 1)[0]
        if not re.match(r"^https?://", url, re.IGNORECASE):
            return
        label = " ".join([url, a.get("alt", ""), a.get("class", ""), a.get("id", "")])
        if JUNK.search(label) or a.get("role") == "presentation" or a.get("aria-hidden") == "true":
            return
        width, height = _dimension(a.get("width")), _dimension(a.get("height"))
        if (0 < width <= 64) or (0 < height <= 32):
            return
        candidate = {
            "visual_url": url, "alt": WS.sub(" ", a.get("alt", "")).strip()[:300],
            "caption": "", "heading": self.heading, "_before": self.recent.strip(),
            "_after": "", "in_main": bool(self.main), "in_article": bool(self.article),
        }
        if self.figures:
            self.figures[-1]["images"].append(candidate)
        self.pending_after.append(candidate)
        self.candidates.append(candidate)


def image_key(url):
    """Same picture at another size -> same key."""
    parts = urlsplit(url)
    path = re.sub(r"-\d{2,4}x\d{2,4}(?=\.\w+$)", "", parts.path)
    path = re.sub(r"@\d(?:\.\d)?x(?=\.\w+$)", "", path)
    query = sorted((k, v) for k, v in parse_qsl(parts.query) if k.lower() not in SIZE_PARAMS)
    return parts.netloc.lower(), path, urlencode(query)


def extract_candidates(html, page_url, source_url):
    """All usable image candidates on one page, deduplicated, in document order."""
    parser = _Extractor(page_url)
    try:
        parser.feed(html)
        parser.close()
    except Exception:   # malformed markup: keep whatever was parsed
        pass
    found = parser.candidates
    scoped = [c for c in found if c["in_article"]] or [c for c in found if c["in_main"]] or found
    title = parser.title or source_url
    out, seen = [], {}
    for c in scoped:
        context = WS.sub(" ", f"{c['_before']} {c['_after'][:CONTEXT_CHARS]}").strip()
        item = {"visual_url": c["visual_url"], "source_url": source_url, "source_title": title[:200],
                "alt": c["alt"], "caption": c["caption"], "heading": c["heading"],
                "context": context[:2 * CONTEXT_CHARS]}
        key = image_key(item["visual_url"])
        if key in seen:
            previous = seen[key]
            if len(item["caption"] + item["alt"]) > len(previous["caption"] + previous["alt"]):
                previous.update(item)
            continue
        seen[key] = item
        out.append(item)
    return out
