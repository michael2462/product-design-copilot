"""Screenshot input: validation (app/images.py) and the /review contract around it."""

import base64
import os
import unittest
from unittest.mock import Mock, patch

from app import config
from app.api import create_app
from app.images import parse_image
from tests.test_api import completed_state

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 64


def data_url(raw, mime="image/png"):
    return f"data:{mime};base64," + base64.b64encode(raw).decode()


class ParseImageTests(unittest.TestCase):
    def test_accepts_png_jpeg_webp(self):
        for raw, mime in ((PNG, "image/png"), (JPEG, "image/jpeg"), (WEBP, "image/webp"),
                          (JPEG, "image/jpg")):
            shot, reason = parse_image(data_url(raw, mime))
            self.assertIsNone(reason, mime)
            self.assertEqual(shot.size, len(raw))
            self.assertNotIn("base64", repr(shot))   # never prints the payload

    def test_rejections(self):
        cases = {
            "not a string": 42,
            "not a data url": "https://example.com/a.png",
            "gif": data_url(b"GIF89a" + b"\x00" * 10, "image/gif"),
            "svg": data_url(b"<svg/>", "image/svg+xml"),
            "bad base64": "data:image/png;base64,***",
            "renamed file": data_url(b"%PDF-1.7 not an image", "image/png"),
            "jpeg declared as png": data_url(JPEG, "image/png"),
        }
        for name, value in cases.items():
            shot, reason = parse_image(value)
            self.assertIsNone(shot, name)
            self.assertTrue(reason, name)

    def test_size_cap(self):
        raw = PNG + b"\x00" * (config.MAX_IMAGE_BYTES + 1 - len(PNG))
        shot, reason = parse_image(data_url(raw))
        self.assertIsNone(shot)
        self.assertIn("MB", reason)


class ScreenshotApiTests(unittest.TestCase):
    def setUp(self):
        self.runner = Mock(return_value=completed_state())
        self.client = create_app(self.runner).test_client()

    def test_screenshot_alone_is_a_valid_request(self):
        url = data_url(PNG)
        response = self.client.post("/review", json={"image": url})
        self.assertEqual(response.status_code, 200)
        self.runner.assert_called_once_with("", url)

    def test_text_review_calls_runner_with_query_only(self):
        self.client.post("/review", json={"query": "signup"})
        self.runner.assert_called_once_with("signup")

    def test_invalid_image_is_400_before_any_work(self):
        response = self.client.post("/review", json={"query": "q", "image": data_url(b"nope")})
        self.assertEqual(response.status_code, 400)
        self.runner.assert_not_called()

    def test_neither_query_nor_image_is_400(self):
        self.assertEqual(self.client.post("/review", json={}).status_code, 400)
        self.assertEqual(self.client.post("/review", json={"query": " "}).status_code, 400)

    def test_image_is_never_logged(self):
        url = data_url(PNG + b"SECRET-PIXELS")
        with patch("app.api.log") as log:
            self.client.post("/review", json={"query": "q", "image": url})
            self.runner.side_effect = RuntimeError("boom")
            self.client.post("/review", json={"query": "q", "image": url})
        logged = repr(log.call_args_list)
        self.assertNotIn(url.split(",", 1)[1][:40], logged)
        self.assertIn("screenshot_kb", logged)

    def test_screenshot_reviews_have_their_own_daily_cap(self):
        class CountingBudget:
            def __init__(self):
                self.counts = {}

            def allow(self, route, limit):
                self.counts[route] = self.counts.get(route, 0) + 1
                return limit == 0 or self.counts[route] <= limit

            def seconds_until_reset(self):
                return 60

        app = create_app(self.runner, usage_budget=CountingBudget()).test_client()
        with patch.dict(os.environ, {"DAILY_LIMIT_REVIEW_IMAGE": "1", "DAILY_LIMIT_REVIEW": "10"}):
            first = app.post("/review", json={"image": data_url(PNG)})
            second = app.post("/review", json={"image": data_url(PNG)})
            text = app.post("/review", json={"query": "still works"})
        self.assertEqual((first.status_code, second.status_code, text.status_code), (200, 429, 200))
        self.assertIn("screenshot reviews", second.json["error"])

    def test_metadata_reports_screenshot(self):
        state = completed_state()
        state["image"] = data_url(PNG)
        self.runner.return_value = state
        body = self.client.post("/review", json={"query": "q", "image": data_url(PNG)}).json
        self.assertTrue(body["metadata"]["screenshot"])
        self.assertNotIn("image", body)
        self.assertNotIn("base64", repr(body))


if __name__ == "__main__":
    unittest.main()
