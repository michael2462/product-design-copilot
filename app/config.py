"""Single source of truth for constants and environment-driven settings.

Before this module existed the same constants (collection name, embedding model,
vector size) were duplicated across scripts/ingest_knowledge_base.py,
scripts/test_retrieval.py and scripts/test_rag_answer.py, and app/api.py imported
PROJECT_ROOT from a file named test_retrieval.py. Everything now reads from here.

Environment values are read when a function is called, not at import, so tests can
patch os.environ and a .env change needs no code change.
"""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# ---- Knowledge base / vector store (must match what ingestion wrote) -------- #
COLLECTION = "product_design_knowledge"
EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIMENSIONS = 1536
TOP_K = 5             # units handed to the generator
CANDIDATE_K = 10      # candidates fetched per search query before fusion

# ---- Review workflow ------------------------------------------------------- #
DEFAULT_CHAT_MODEL = "gpt-4.1-mini"
MAX_ATTEMPTS = 2      # generation attempts per review, shared by every retry path
MAX_QUERY_CHARS = 4000
MAX_BODY_BYTES = 64 * 1024

# ---- Screenshot reviews ----------------------------------------------------- #
# One image per /review request, held in memory for that request only. The browser
# downsizes and re-encodes before upload (which also strips EXIF/location metadata),
# so real uploads are usually well under 1 MB. The caps keep the JSON body below the
# 4.5 MB request limit of serverless hosts such as Vercel.
MAX_IMAGE_BYTES = 3 * 1024 * 1024          # decoded image
MAX_REVIEW_BODY_BYTES = 4_400_000          # base64 image + question + JSON
IMAGE_TYPES = ("image/png", "image/jpeg", "image/webp")
DEFAULT_IMAGE_QUERY = ("Review this screen for usability problems: layout, visual hierarchy, "
                       "labels, readability and interaction issues.")

# ---- Visual research ------------------------------------------------------- #
DEFAULT_VISUAL_RESEARCH_WEBHOOK = "http://localhost:5678/webhook/product-design-visual-research"
DEFAULT_VISUAL_RESEARCH_TIMEOUT = 120.0
MAX_SOURCE_URLS = 6
MAX_URL_CHARS = 2048
MAX_TEXT_FIELD_CHARS = 2000


def env_str(name, default=""):
    return os.getenv(name, "").strip() or default


def env_float(name, default):
    """Positive float from the environment, or the default when unset/invalid."""
    try:
        value = float(os.getenv(name, "").strip())
    except ValueError:
        return default
    return value if value > 0 else default


def env_int(name, default, *, minimum=0):
    try:
        value = int(os.getenv(name, "").strip())
    except ValueError:
        return default
    return value if value >= minimum else default


def chat_model():
    return env_str("OPENAI_CHAT_MODEL", DEFAULT_CHAT_MODEL)


def qdrant_url():
    return env_str("QDRANT_URL", "http://localhost:6333")


def openai_timeout():
    return env_float("OPENAI_TIMEOUT_SECONDS", 60.0)


def visual_research_config():
    """(webhook_url, timeout_seconds) for the n8n workflow, read per request."""
    return (env_str("N8N_VISUAL_RESEARCH_WEBHOOK_URL", DEFAULT_VISUAL_RESEARCH_WEBHOOK),
            env_float("N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS", DEFAULT_VISUAL_RESEARCH_TIMEOUT))


def research_cache_dir():
    """Directory for finished research results, shared by all worker processes."""
    import tempfile
    return env_str("RESEARCH_CACHE_DIR", str(Path(tempfile.gettempdir()) / "pdc-research-cache"))


def rate_limit(name, default):
    """Requests per minute per client for one route; 0 disables the limit."""
    return env_int(f"RATE_LIMIT_{name}_PER_MINUTE", default)


# ---- Public deployment ------------------------------------------------------ #
USAGE_COLLECTION = "pdc_usage"   # global daily request counters (no vectors)


def env_bool(name, default):
    raw = os.getenv(name, "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def qdrant_api_key():
    """API key for a hosted Qdrant (Qdrant Cloud); None for an open local instance."""
    return env_str("QDRANT_API_KEY") or None


def daily_limit(name):
    """Requests per UTC day for one route across ALL instances; 0 (default) disables."""
    return env_int(f"DAILY_LIMIT_{name}", 0)


def email_enabled():
    """Whether "Email this research" may be used. Turned off on the public demo."""
    return env_bool("EMAIL_ENABLED", True)


def trust_proxy_headers():
    """Behind a reverse proxy (Vercel, Render...): take the client IP from X-Forwarded-For."""
    return env_bool("TRUST_PROXY_HEADERS", False)
