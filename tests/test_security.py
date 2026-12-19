"""Outbound URL safety (SSRF) and rate limiting."""

import os
import unittest
from unittest.mock import patch

from app.security import RateLimiter, check_public_url

PUBLIC = lambda host: {"93.184.216.34"}   # noqa: E731
PRIVATE = lambda host: {"10.0.0.5"}       # noqa: E731


class UrlSafetyTests(unittest.TestCase):
    def test_public_urls_pass_and_are_normalized(self):
        url, reason = check_public_url("  HTTPS://Example.ORG/a?b=1#frag ", resolve=PUBLIC)
        self.assertIsNone(reason)
        self.assertEqual(url, "https://example.org/a?b=1")

    def test_markdown_links_are_unwrapped(self):
        url, reason = check_public_url("[NN/g](https://www.nngroup.com/x/)", resolve=PUBLIC)
        self.assertEqual((url, reason), ("https://www.nngroup.com/x/", None))

    def test_internal_targets_are_blocked(self):
        blocked = [
            "http://localhost:5678/webhook", "http://127.0.0.1/", "http://10.1.2.3/",
            "http://192.168.0.1/", "http://169.254.169.254/latest/meta-data/",
            "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://2130706433/",
            "http://0x7f.0.0.1/", "http://0/", "http://qdrant:6333/collections",
            "http://host.docker.internal:5678/", "http://printer.local/", "http://app.localhost/",
            "file:///etc/passwd", "ftp://example.org/", "http://user:pw@example.org/",
            "javascript:alert(1)", "https://", "http://[bad/",
        ]
        for url in blocked:
            with self.subTest(url=url):
                self.assertIsNotNone(check_public_url(url, resolve=PUBLIC)[1])

    def test_dns_names_resolving_to_private_addresses_are_blocked(self):
        self.assertIsNotNone(check_public_url("https://evil.example.com/", resolve=PRIVATE)[1])

    def test_unresolvable_host_is_allowed(self):
        def fail(host):
            raise OSError("nxdomain")
        self.assertIsNone(check_public_url("https://does-not-exist.example/", resolve=fail)[1])

    def test_optional_allowlist(self):
        with patch.dict(os.environ, {"VISUAL_RESEARCH_ALLOWED_HOSTS": "nngroup.com, gov.uk"}):
            self.assertIsNone(check_public_url("https://www.nngroup.com/a", resolve=PUBLIC)[1])
            self.assertIsNone(check_public_url("https://design-system.service.gov.uk/", resolve=PUBLIC)[1])
            self.assertIsNotNone(check_public_url("https://example.org/", resolve=PUBLIC)[1])
            self.assertIsNotNone(check_public_url("https://notnngroup.com/", resolve=PUBLIC)[1])
            # Image probes skip the allowlist (CDN hosts) but keep the address checks.
            self.assertIsNone(check_public_url("https://lh3.googleusercontent.com/x",
                                               resolve=PUBLIC, use_allowlist=False)[1])
            self.assertIsNotNone(check_public_url("http://127.0.0.1/x", use_allowlist=False)[1])

    def test_overlong_url_is_rejected(self):
        self.assertIsNotNone(check_public_url("https://example.org/" + "a" * 3000, resolve=PUBLIC)[1])


class RateLimiterTests(unittest.TestCase):
    def test_sliding_window(self):
        now = [0.0]
        limiter = RateLimiter(clock=lambda: now[0])
        self.assertTrue(limiter.allow("ip", 2)[0])
        self.assertTrue(limiter.allow("ip", 2)[0])
        allowed, retry_after = limiter.allow("ip", 2)
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry_after, 1)
        self.assertTrue(limiter.allow("other-ip", 2)[0])   # per client
        now[0] = 61.0
        self.assertTrue(limiter.allow("ip", 2)[0])          # window slid

    def test_zero_disables(self):
        limiter = RateLimiter()
        self.assertTrue(all(limiter.allow("ip", 0)[0] for _ in range(100)))


if __name__ == "__main__":
    unittest.main()
