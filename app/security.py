"""Request-level protections: per-client rate limiting and outbound URL safety.

Rate limiting
    /review costs three to five model calls and /visual-research fetches pages and
    calls a model. Both are unauthenticated, and the Docker image publishes port 5000
    on every interface, so anyone on the network could spend the OpenAI budget. A
    small in-memory sliding window per client IP caps that. It is per process: with
    several gunicorn workers the effective limit is workers x limit, which is still a
    hard ceiling. Set RATE_LIMIT_<ROUTE>_PER_MINUTE=0 to disable.

Outbound URL safety (SSRF)
    /visual-research receives URLs from the client and the server fetches them. Only
    public http(s) URLs may pass: no credentials in the URL, no localhost or
    single-label/internal host names (Docker service names such as "qdrant" are
    single-label), no private, loopback, link-local, reserved or multicast IP
    addresses in any notation, and no host name that resolves to one.
    The fetcher re-checks every redirect hop the same way. An optional allowlist
    (VISUAL_RESEARCH_ALLOWED_HOSTS) restricts sources further.
"""

from __future__ import annotations

from collections import deque
import ipaddress
import re
import socket
import threading
import time
from urllib.parse import urlsplit, urlunsplit

from app import config

# --------------------------------------------------------------------------- #
#  Rate limiting                                                              #
# --------------------------------------------------------------------------- #


class RateLimiter:
    """Sliding one-minute window per key. allow() returns (allowed, retry_after_s)."""

    def __init__(self, clock=time.monotonic):
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()
        self._clock = clock

    def allow(self, key, limit, window=60.0):
        if limit <= 0:
            return True, 0
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= window:
                hits.popleft()
            if len(hits) >= limit:
                return False, max(1, int(window - (now - hits[0])) + 1)
            hits.append(now)
            if len(self._hits) > 10_000:   # bound memory: drop idle keys
                for stale in [k for k, v in self._hits.items() if not v]:
                    del self._hits[stale]
            return True, 0


# --------------------------------------------------------------------------- #
#  Outbound URL safety                                                        #
# --------------------------------------------------------------------------- #

_MARKDOWN_LINK = re.compile(r"^\[[^\]]*\]\((https?://[^\s)]+)\)$", re.IGNORECASE)
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".intranet", ".lan", ".home.arpa")


def _ip_from_host(host):
    """Parse IP literals in any notation browsers and libc accept (incl. 2130706433, 0x7f.1)."""
    try:
        return ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        pass
    try:
        return ipaddress.ip_address(socket.inet_aton(host))   # decimal/hex/octal IPv4 forms
    except (OSError, ValueError):
        return None


def _is_public_ip(ip):
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _resolve(host):
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return {info[4][0] for info in infos}


def allowed_hosts():
    raw = config.env_str("VISUAL_RESEARCH_ALLOWED_HOSTS")
    return [h.strip().lower().lstrip(".") for h in raw.split(",") if h.strip()]


def check_public_url(raw, *, resolve=None):
    """Return (normalized_url, None) for a safe public URL, else (None, reason).

    Markdown links "[title](https://...)" are unwrapped, as the n8n workflow allows.
    A host name that does not resolve is allowed: it cannot be fetched either, and
    rejecting it would make validation depend on the network.
    """
    resolve = resolve or _resolve
    if not isinstance(raw, str) or not raw.strip():
        return None, "must be a non-empty string"
    url = raw.strip()
    match = _MARKDOWN_LINK.match(url)
    if match:
        url = match.group(1)
    if len(url) > config.MAX_URL_CHARS:
        return None, f"must be at most {config.MAX_URL_CHARS} characters"
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None, "is not a valid URL"
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None, "must be an http or https URL"
    if parts.username or parts.password:
        return None, "must not contain credentials"
    host = parts.hostname.lower().rstrip(".")
    ip = _ip_from_host(host)
    if ip is not None:
        if not _is_public_ip(ip):
            return None, "must point to a public address"
    else:
        if host == "localhost" or host.endswith(_BLOCKED_SUFFIXES) or "." not in host:
            return None, "must point to a public host"
        allow = allowed_hosts()
        if allow and not any(host == h or host.endswith("." + h) for h in allow):
            return None, "host is not on the allowed list"
        try:
            addresses = resolve(host)
        except (OSError, UnicodeError):
            addresses = set()
        for address in addresses:
            resolved = _ip_from_host(address.split("%", 1)[0])
            if resolved is not None and not _is_public_ip(resolved):
                return None, "must point to a public address"
    netloc = host if port is None else f"{host}:{port}"
    if ":" in host and ip is not None:   # IPv6 literal
        netloc = f"[{host}]" if port is None else f"[{host}]:{port}"
    return urlunsplit((parts.scheme.lower(), netloc, parts.path or "/", parts.query, "")), None
