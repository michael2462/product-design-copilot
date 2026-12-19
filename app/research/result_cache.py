"""The finished-research cache, shared by every worker process on this machine.

Why files and not memory
    gunicorn runs two worker processes. "Email this research" must send exactly the
    result the user saw, but the email request can land on the other worker. With an
    in-memory cache that worker had nothing cached, so it ran the whole research
    again: a second model call, and possibly different examples in the email.
    A directory that every process can read fixes this with no extra service: no
    Redis, no database, nothing new to run or secure.

How it works
    One JSON file per entry, <key>.json, where key is a SHA-256 hex digest. The
    file's modification time is its age; entries older than ttl are misses.
    Writes go to a temporary file in the same directory and are then renamed into
    place with os.replace, which is atomic, so a reader never sees half an entry.
    Any read or write problem (missing file, bad JSON, full disk) behaves like a
    cache miss: the research simply runs again. The cache can never fail a request.

Location: RESEARCH_CACHE_DIR, default <system temp>/pdc-research-cache
(/tmp/pdc-research-cache in the container, shared by both workers).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import tempfile
import time

_KEY = re.compile(r"^[0-9a-f]{64}$")


class FileCache:
    def __init__(self, directory, ttl, max_items=256):
        self.directory = Path(directory)
        self.ttl = ttl
        self.max_items = max_items

    def _path(self, key):
        if not _KEY.match(key):            # keys are hashes we made; never a path
            raise ValueError("cache key must be a SHA-256 hex digest")
        return self.directory / f"{key}.json"

    def get(self, key):
        path = self._path(key)
        try:
            if time.time() - path.stat().st_mtime >= self.ttl:
                path.unlink(missing_ok=True)
                return None
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def put(self, key, value):
        path = self._path(key)
        tmp = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.directory, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(value, handle, ensure_ascii=False)
            os.replace(tmp, path)
            tmp = None
            self._prune()
        except (OSError, TypeError, ValueError):
            pass
        finally:
            if tmp:
                Path(tmp).unlink(missing_ok=True)

    def _prune(self):
        """Keep the newest max_items entries."""
        entries = []
        for path in self.directory.glob("*.json"):
            try:
                entries.append((path.stat().st_mtime, path))
            except OSError:                 # removed by another process meanwhile
                pass
        for _, path in sorted(entries)[:-self.max_items]:
            path.unlink(missing_ok=True)

    def clear(self):
        for path in self.directory.glob("*.json"):
            path.unlink(missing_ok=True)
