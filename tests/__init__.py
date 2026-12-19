"""Offline test suite: python -m unittest discover -s tests -t . -v  (no network, no keys)."""

import logging

from app.observability import get_logger

get_logger().setLevel(logging.CRITICAL)   # keep test output readable
