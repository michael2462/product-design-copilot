"""Ingestion: load the Markdown knowledge base into Qdrant as embeddings.

Run from the project root, once per knowledge-base change:

    python scripts/ingest_knowledge_base.py

What it does, per file:
    1. discover  - only numbered .md files directly inside the 11 category folders
    2. parse     - validate YAML frontmatter and the 7 required Markdown sections
    3. embed     - one OpenAI embedding per unit (text-embedding-3-small, 1536 dims)
    4. upsert    - one Qdrant point per unit, id = uuid5 of its project path

Chunking, in this project
    One knowledge unit = one file = one chunk = one vector. The units are already
    short and self-contained (that is the "standalone_semantic_unit" strategy in
    their frontmatter), so no splitter is used. Simple, and it keeps every citation
    pointing at a whole, readable document.

What gets embedded vs stored
    Embedded: the title plus the actionable sections. The Sources bibliography is
    deliberately excluded, so bibliographies do not skew similarity.
    Stored as payload: all metadata plus the complete body text, which is what the
    generation step later receives as context.

Safety properties
    * The collection is checked, never reconfigured. It is created only when asked
      with --create-collection and only if it does not exist yet.
    * Point ids come from the project-relative path, so re-running upserts the same
      points instead of duplicating them. Renaming a file changes its id.
    * A parse or embedding failure skips that one file and keeps going; a failed
      Qdrant write stops the run, because a half-written collection is worse.
    * Every run prints a summary: discovered / embedded / written / skipped.
      A healthy run reads 82 / 82 / 82 / 0.

    python scripts/ingest_knowledge_base.py --create-collection
        also creates the collection first if it is missing (a new hosted cluster)

Environment: OPENAI_API_KEY is required; QDRANT_URL defaults to
http://localhost:6333; QDRANT_API_KEY is needed for a hosted cluster (Qdrant Cloud). Project-root .env is loaded without overriding existing
environment variables.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import re
import sys
from uuid import NAMESPACE_URL, uuid5


if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import (COLLECTION, EMBEDDING_DIMENSIONS as DIMENSIONS,  # noqa: E402
                        EMBEDDING_MODEL as MODEL, PROJECT_ROOT)

KB_ROOT = PROJECT_ROOT / "knowledge-base"
CATEGORIES = (
    "01-ux-heuristics",
    "02-information-architecture-navigation",
    "03-interaction-cognitive-principles",
    "04-common-ux-patterns",
    "05-forms-multistep-flows",
    "06-accessibility",
    "07-mobile-web-conventions",
    "08-ux-antipatterns",
    "09-human-ai-interaction",
    "10-complex-enterprise-systems",
    "11-dashboards-data-visualization",
)
SECTIONS = (
    "Principle", "Why it matters", "Look for", "Review questions",
    "Possible improvements", "Context and exceptions", "Sources",
)


def discover_files() -> list[Path]:
    """Find the knowledge-unit files to ingest, in a stable order.

    Output: sorted list of paths matching NN-NN-slug.md directly inside one of the
    11 known category folders, where the leading NN matches the folder number.

    Everything else is ignored on purpose - ALL_KB_REVIEW.md, README.md,
    SOURCES.md, SCHEMA.md and the JSON manifests are documentation about the
    knowledge base, not knowledge units, and must never be embedded.

    Raises: ValueError if a category folder is missing. Allow only numbered units
    directly inside the known category folders.
    """
    missing = [name for name in CATEGORIES if not (KB_ROOT / name).is_dir()]
    if missing:
        raise ValueError(f"Missing knowledge-base folders: {', '.join(missing)}")
    return sorted(
        path
        for category in CATEGORIES
        for path in (KB_ROOT / category).glob("*.md")
        if path.is_file()
        and re.fullmatch(rf"{category[:2]}-\d{{2}}-[a-z0-9-]+\.md", path.name)
    )


def parse_unit(path: Path, yaml) -> tuple[dict, str]:
    """Read one knowledge unit and prepare it for Qdrant.

    Input:  path - the .md file; yaml - the PyYAML module, injected by main().
    Output: (payload, embedding_text)
            payload        what Qdrant stores: title, category, applies_to,
                           evidence_level, tags, source, source_url, source_file
                           and the full body text.
            embedding_text what is actually embedded: the title plus every section
                           except Sources.

    Validation is strict and fails the file rather than storing something broken:
    frontmatter must parse, title/category/evidence_level must be present, the
    frontmatter category must match the containing folder, and all 7 Markdown
    sections must exist and be non-empty.

    Note source and source_url end up as LISTS when frontmatter omits them, since
    they are then derived from the "## Sources" bullets. The UI and the graph both
    handle either shape. Return a JSON-safe payload and title plus guidance for
    embedding.
    """
    # Preserve the original body, including its whitespace and line endings.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        raw = handle.read()
    lines = raw.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        raise ValueError("Missing opening YAML frontmatter delimiter")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError("Missing closing YAML frontmatter delimiter")
    metadata = yaml.safe_load("".join(lines[1:end]))
    if not isinstance(metadata, dict):
        raise ValueError("Frontmatter must be a YAML mapping")
    for field in ("title", "category", "evidence_level"):
        if not isinstance(metadata.get(field), str) or not metadata[field].strip():
            raise ValueError(f"Missing or invalid {field}")
    if metadata["category"] != path.parent.name:
        raise ValueError("Frontmatter category does not match its folder")
    for field in ("applies_to", "tags", "source", "source_url"):
        value = metadata.get(field)
        if value is None and field in ("source", "source_url"):
            continue  # These fields may instead be recorded under ## Sources.
        valid = isinstance(value, str) and bool(value.strip())
        if isinstance(value, list):
            valid = bool(value) and all(isinstance(item, str) and item.strip() for item in value)
        if not valid or (field == "tags" and not isinstance(value, list)):
            raise ValueError(f"Missing or invalid {field}")

    body = "".join(lines[end + 1:])
    headings = list(re.finditer(r"^##[ \t]+([^\r\n]+)\r?$", body, re.MULTILINE))
    sections = {}
    for i, heading in enumerate(headings):
        name = heading.group(1).strip()
        if name in sections:
            raise ValueError(f"Duplicate Markdown section: {name}")
        stop = headings[i + 1].start() if i + 1 < len(headings) else len(body)
        sections[name] = body[heading.end():stop].strip()
    for name in SECTIONS:
        if not sections.get(name):
            raise ValueError(f"Missing or empty Markdown section: {name}")

    sources = sections["Sources"]
    source_lines = [line.strip().removeprefix("- ") for line in sources.splitlines() if line.strip()]
    urls = list(dict.fromkeys(re.findall(r"https?://[^\s<>]+", sources)))
    payload = {field: metadata[field] for field in
               ("title", "category", "applies_to", "evidence_level", "tags")}
    payload.update(
        source=metadata.get("source") or source_lines,
        source_url=metadata.get("source_url") or urls,
        source_file=path.relative_to(PROJECT_ROOT).as_posix(),
        text=body,
    )
    # Embed the title and actionable guidance, excluding YAML and bibliography.
    guidance = "\n\n".join(f"## {name}\n{sections[name]}" for name in SECTIONS if name != "Sources")
    return payload, f"{metadata['title']}\n\n{guidance}"


def main() -> int:
    """Run the full ingestion and print a summary.

    Exit code 0 only when every discovered file was written to Qdrant; 1 otherwise,
    so a partial ingestion is never reported as success.
    """
    files = []
    embedded = 0
    written = 0
    openai_client = None
    qdrant = None
    try:
        files = discover_files()
        if not files:
            raise ValueError("No knowledge-unit Markdown files discovered")
        try:
            from dotenv import load_dotenv
        except ImportError as exc:
            raise ValueError("Missing python-dotenv. Install requirements.txt before ingestion") from exc
        load_dotenv(PROJECT_ROOT / ".env", override=False)
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise ValueError("Missing OPENAI_API_KEY environment variable")
        try:
            import yaml
            from openai import OpenAI
            from qdrant_client import QdrantClient, models
        except ImportError as exc:
            raise ValueError("Missing dependencies. Install requirements.txt before ingestion") from exc

        qdrant_url = os.environ.get("QDRANT_URL", "").strip() or "http://localhost:6333"
        qdrant_key = os.environ.get("QDRANT_API_KEY", "").strip() or None
        try:
            qdrant = QdrantClient(url=qdrant_url, api_key=qdrant_key, timeout=30)
            if "--create-collection" in sys.argv[1:] and not qdrant.collection_exists(COLLECTION):
                qdrant.create_collection(COLLECTION, vectors_config=models.VectorParams(
                    size=DIMENSIONS, distance=models.Distance.COSINE))
                print(f"Created collection {COLLECTION} ({DIMENSIONS}-d, Cosine)")
            collection = qdrant.get_collection(COLLECTION)
        except Exception as exc:
            raise ValueError(
                f"Cannot access Qdrant collection {COLLECTION}: {type(exc).__name__}. "
                "Check QDRANT_URL, that Qdrant is running, and that the collection exists."
            ) from exc
        vectors = collection.config.params.vectors
        if not isinstance(vectors, models.VectorParams) or (
            vectors.size != DIMENSIONS or vectors.distance != models.Distance.COSINE
        ):
            raise ValueError("Existing collection must use an unnamed 1536-dimensional Cosine vector")

        openai_client = OpenAI(api_key=api_key, timeout=60, max_retries=2)
        for path in files:
            relative_path = path.relative_to(PROJECT_ROOT).as_posix()
            try:
                payload, embedding_text = parse_unit(path, yaml)
            except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
                print(f"FAILED {relative_path}: Markdown/frontmatter: {exc}", file=sys.stderr)
                continue
            try:
                response = openai_client.embeddings.create(
                    model=MODEL, dimensions=DIMENSIONS,
                    input=embedding_text, encoding_format="float",
                )
                vector = response.data[0].embedding
                if len(vector) != DIMENSIONS or not all(math.isfinite(value) for value in vector):
                    raise ValueError("Invalid embedding vector")
                embedded += 1
            except Exception as exc:
                # Avoid logging API exception bodies, which can include credentials.
                status = getattr(exc, "status_code", None)
                print(
                    f"FAILED {relative_path}: embedding failure ({type(exc).__name__}, "
                    f"HTTP status {status}); check API credentials, quota, connection, and input size.",
                    file=sys.stderr,
                )
                continue
            # A stable project-relative path produces a valid UUID independent of
            # file contents or checkout location. Renaming a file changes its ID.
            point_id = str(uuid5(NAMESPACE_URL, f"{COLLECTION}/{relative_path}"))
            try:
                result = qdrant.upsert(
                    collection_name=COLLECTION,
                    points=[models.PointStruct(id=point_id, vector=vector, payload=payload)],
                    wait=True,
                )
                if result.status != models.UpdateStatus.COMPLETED:
                    raise ValueError("Qdrant did not confirm completion")
                written += 1
            except Exception as exc:
                print(
                    f"FAILED {relative_path}: Qdrant write not confirmed ({type(exc).__name__}). "
                    "Stopping; remaining files are skipped. Rerunning safely upserts the same IDs.",
                    file=sys.stderr,
                )
                return 1
        return 0 if written == len(files) else 1
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        print("\nIngestion summary")
        print(f"Files discovered: {len(files)}")
        print(f"Files successfully embedded: {embedded}")
        print(f"Points written to Qdrant (confirmed): {written}")
        print(f"Skipped/failed files: {len(files) - written}")
        for client in (openai_client, qdrant):
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass


if __name__ == "__main__":
    sys.exit(main())
