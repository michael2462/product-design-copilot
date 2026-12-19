"""Visual research engine: extraction, deduplication, shortlist, ranking, caching, email."""

import os
import struct
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from app.research import service
from app.research.result_cache import FileCache
from app.research.extract import extract_candidates, image_key
from app.research.fetch import PAGE_CACHE, Page
from tests.fakes import FakeOpenAI

PAGE = """<html><head><title>Progressive Disclosure &ndash; NN/g</title></head><body>
<header><img src="/logo.svg" alt="Company"></header>
<nav><img src="/menu-hero.png" alt="Menu"></nav>
<main>
  <article>
    <h2>Staged disclosure in forms</h2>
    <p>Long forms overwhelm users; splitting them helps.</p>
    <figure>
      <img data-src="/img/form-steps.png" src="data:image/gif;base64,AAAA" alt="Checkout split into three steps">
      <figcaption>A checkout form split into short steps</figcaption>
    </figure>
    <p>After the figure, more explanation about optional fields.</p>
    <img srcset="/img/advanced-320.png 320w, /img/advanced-1280.png 1280w" alt="Advanced settings collapsed">
    <img src="/img/advanced-1280.png?w=640" alt="dup at another size">
    <img src="/img/pixel.gif" width="1" height="1" alt="">
    <img src="/img/author-jane.jpg" alt="Jane">
    <img src="/img/deco.png" aria-hidden="true">
    <picture><source srcset="/img/pic-big.webp 2x"><img src="/img/pic-small.png" alt="Picture element"></picture>
  </article>
  <img src="/img/outside-article.png" alt="Not in the article">
</main>
<footer><img src="/img/footer-badge.png" alt="badge"></footer>
</body></html>"""


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.items = extract_candidates(PAGE, "https://www.nngroup.com/articles/pd/",
                                        "https://www.nngroup.com/articles/pd/")
        self.urls = [c["visual_url"] for c in self.items]

    def test_keeps_article_images_with_context(self):
        first = self.items[0]
        self.assertEqual(first["visual_url"], "https://www.nngroup.com/img/form-steps.png")
        self.assertEqual(first["caption"], "A checkout form split into short steps")
        self.assertEqual(first["heading"], "Staged disclosure in forms")
        self.assertIn("Long forms overwhelm users", first["context"])
        self.assertIn("optional fields", first["context"])           # text after the image
        self.assertEqual(first["source_title"], "Progressive Disclosure – NN/g")

    def test_largest_srcset_and_picture_source(self):
        self.assertIn("https://www.nngroup.com/img/advanced-1280.png", self.urls)
        self.assertIn("https://www.nngroup.com/img/pic-big.webp", self.urls)

    def test_drops_chrome_junk_and_out_of_scope_images(self):
        joined = " ".join(self.urls)
        for fragment in ("logo", "menu-hero", "pixel", "author-jane", "deco", "outside-article",
                         "footer-badge", "data:"):
            self.assertNotIn(fragment, joined)

    def test_size_variants_are_one_candidate(self):
        self.assertEqual(sum("advanced-1280" in u for u in self.urls), 1)
        self.assertEqual(image_key("https://a.com/x-1024x768.png?w=300&q=50"),
                         image_key("https://A.com/x.png"))
        self.assertNotEqual(image_key("https://a.com/x.png?id=1"), image_key("https://a.com/x.png?id=2"))

    def test_malformed_html_does_not_raise(self):
        html = "<div><p>Unclosed <b>tags <img src='/a.png' alt='x'><figure><figcaption>cap"
        self.assertEqual(extract_candidates(html, "https://a.com/", "s")[0]["visual_url"],
                         "https://a.com/a.png")
        self.assertEqual(extract_candidates("", "https://a.com/", "s"), [])


def candidate(i, alt="", caption="", context=""):
    return {"visual_url": f"https://a.com/{i}.png", "source_url": "https://a.com/",
            "source_title": "A", "alt": alt, "caption": caption, "heading": "", "context": context}


def png(width, height):
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", width, height) + b"\x08\x02\x00\x00\x00"


class ShortlistAndRankTests(unittest.TestCase):
    def test_shortlist_prefers_relevant_described_images(self):
        pool = [candidate(i) for i in range(30)]
        pool[25] = candidate(25, alt="Checkout form with few fields", caption="Short checkout form")
        picked = service.shortlist(pool, "checkout form has too many fields", "Minimize input", limit=5)
        self.assertEqual(picked[0]["visual_url"], "https://a.com/25.png")
        self.assertEqual(len(picked), 5)

    def test_rank_restricts_ids_and_drops_bad_choices(self):
        pool = [candidate(1), candidate(2), candidate(3)]
        client = FakeOpenAI(visual_selection={"assessments": [], "examples": [
            {"candidate_id": "visual_2", "why_relevant": "Shows it", "takeaway": "Do it"},
            {"candidate_id": "visual_2", "why_relevant": "again", "takeaway": "dup"},
            {"candidate_id": "visual_3", "why_relevant": " ", "takeaway": "empty why"},
            {"candidate_id": "visual_1", "why_relevant": "Also", "takeaway": "Too"}]})
        picked = service.rank(client, "issue", "principle", pool)
        self.assertEqual([c["visual_url"] for c, _, _, _ in picked],
                         ["https://a.com/2.png", "https://a.com/1.png"])
        schema = client.calls[0][1]["response_format"]["json_schema"]["schema"]
        enum = schema["properties"]["examples"]["items"]["properties"]["candidate_id"]["enum"]
        self.assertEqual(enum, ["visual_1", "visual_2", "visual_3"])
        self.assertNotIn("visual_url", client.payload(0)["candidates"][0])   # no URLs to copy

    def test_internal_candidate_ids_never_reach_the_reader(self):
        # Seen live: "This image shares the same heading and context as visual_13".
        client = FakeOpenAI(visual_selection={"assessments": [], "examples": [
            {"candidate_id": "visual_1",
             "why_relevant": "Same heading as visual_13, with a guest checkout button.",
             "takeaway": "Offer guest checkout (visual_2) before any account step."}]})
        (_, _, why, takeaway), = service.rank(client, "issue", "principle", [candidate(1)])
        self.assertEqual(why, "Same heading as another image, with a guest checkout button.")
        self.assertEqual(takeaway, "Offer guest checkout before any account step.")

    def test_talk_about_inputs_is_removed(self):
        # The cards must read as design guidance, not as a report on HTML attributes.
        cases = {
            "The alt text describes a checkout split into three steps.":
                "A checkout split into three steps.",
            "The caption indicates that the form groups related fields.":
                "The form groups related fields.",
            "Shows inline validation, as the caption states, next to each field.":
                "Shows inline validation next to each field.",
            "Shows a progress bar.": "Shows a progress bar.",
        }
        for raw, clean in cases.items():
            self.assertEqual(service._clean(raw), clean)

    def test_near_duplicates_from_one_page_are_dropped(self):
        pool = [candidate(1), candidate(2), candidate(3)]
        client = FakeOpenAI(visual_selection={"assessments": [], "examples": [
            {"candidate_id": "visual_1", "title": "Checkout progress indicator with three steps",
             "why_relevant": "Shows steps", "takeaway": "Show progress"},
            {"candidate_id": "visual_2", "title": "Checkout progress indicator, three steps",
             "why_relevant": "Same figure, cropped", "takeaway": "Show progress"},
            {"candidate_id": "visual_3", "title": "Guest checkout button above sign-in",
             "why_relevant": "Guest path", "takeaway": "Offer guest checkout"}]})
        picked = service.rank(client, "issue", "principle", pool)
        self.assertEqual([title for _, title, _, _ in picked],
                         ["Checkout progress indicator with three steps",
                          "Guest checkout button above sign-in"])

    def test_only_digital_interfaces_are_kept(self):
        pool = [candidate(1), candidate(2)]
        client = FakeOpenAI(visual_selection={
            "assessments": [
                {"candidate_id": "visual_1", "pictured": "wrong-way road signs",
                 "depicts": "real_world_analogy"},
                {"candidate_id": "visual_2", "pictured": "form with an inline ZIP error",
                 "depicts": "digital_interface"}],
            "examples": [
                {"candidate_id": "visual_1", "title": "Wrong-way road sign",
                 "why_relevant": "Warns drivers", "takeaway": "Make errors visible"},
                {"candidate_id": "visual_2", "title": "Inline ZIP error",
                 "why_relevant": "Shows the fix", "takeaway": "Say what format is expected"}]})
        picked = service.rank(client, "issue", "principle", pool)
        self.assertEqual([t for _, t, _, _ in picked], ["Inline ZIP error"])
        schema = client.calls[0][1]["response_format"]["json_schema"]["schema"]
        self.assertEqual(schema["required"], ["assessments", "examples"])   # classify first

    def test_publisher_and_basis(self):
        self.assertEqual(service.publisher("https://www.nngroup.com/articles/x/"),
                         "Nielsen Norman Group")
        self.assertEqual(service.publisher("https://m3.material.io/components"), "Material Design")
        self.assertEqual(service.publisher("https://example.org/a"), "example.org")
        self.assertEqual(service.basis_of(candidate(1, alt="a", caption="c")), "caption")
        self.assertEqual(service.basis_of(candidate(1, alt="a")), "description")
        self.assertEqual(service.basis_of(candidate(1, context="text")), "article_text")


PAYLOAD ={"issue": "Checkout asks for too much", "principle": "Minimize Unnecessary Input",
           "source_urls": ["https://www.nngroup.com/articles/pd/"]}
SELECTION = {"assessments": [], "examples": [
    {"candidate_id": "visual_1", "why_relevant": "Caption shows staged checkout", "takeaway": "Split it"},
    {"candidate_id": "visual_2", "why_relevant": "Collapsed advanced settings", "takeaway": "Hide extras"}]}


def page(url):
    return Page(url, url, True, 200, html=PAGE)


def temp_cache(test):
    """A FileCache in a fresh temporary directory, removed after the test."""
    directory = tempfile.TemporaryDirectory()
    test.addCleanup(directory.cleanup)
    return FileCache(directory.name, ttl=3600)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        patch.object(service, "RESULT_CACHE", temp_cache(self)).start()
        PAGE_CACHE.clear()
        self.fetch = patch("app.research.service.fetch_pages",
                           side_effect=lambda urls: [page(u) for u in urls]).start()
        self.images = patch("app.research.service.images_available",
                            side_effect=lambda urls: [True] * len(urls)).start()
        patch("app.security._resolve", return_value={"93.184.216.34"}).start()
        self.addCleanup(patch.stopall)

    def test_completed_research_matches_contract(self):
        client = FakeOpenAI(visual_selection=SELECTION)
        result, status = service.run_visual_research(PAYLOAD, client)
        self.assertEqual(status, 200)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["topic"], PAYLOAD["principle"])
        self.assertEqual(set(result), {"status", "topic", "issue", "principle", "examples",
                                       "email_sent", "email_reason"})
        # The original five fields, plus title, publisher and basis for the cards.
        self.assertEqual(set(result["examples"][0]), {"source_title", "source_url", "visual_url",
                                                      "why_relevant", "takeaway", "title",
                                                      "publisher", "basis"})
        self.assertEqual(result["examples"][0]["publisher"], "Nielsen Norman Group")
        self.assertIn(result["examples"][0]["basis"], {"caption", "description", "article_text"})
        self.assertEqual(result["examples"][0]["source_url"], PAYLOAD["source_urls"][0])
        self.assertEqual((result["email_sent"], result["email_reason"]), (False, "No email provided"))

    def test_unusable_images_are_never_offered_for_ranking(self):
        # Broken, hotlink-blocked or icon-sized images are probed out before the model
        # call, so the model chooses only among images that will render as examples.
        probed = []

        def probe(urls):
            probed.append(list(urls))
            return [False] + [True] * (len(urls) - 1)
        self.images.side_effect = probe
        client = FakeOpenAI(visual_selection=SELECTION)
        result, _ = service.run_visual_research(PAYLOAD, client)
        dropped = probed[0][0]
        offered = [c["file"] for c in client.payload(0)["candidates"]]
        self.assertEqual(len(offered), len(probed[0]) - 1)
        self.assertNotIn(dropped.rsplit("/", 1)[-1].split("?")[0][:80], offered)
        self.assertNotIn(dropped, [e["visual_url"] for e in result["examples"]])

    def test_no_usable_images_skips_the_model_call(self):
        self.images.side_effect = lambda urls: [False] * len(urls)
        client = FakeOpenAI(visual_selection=SELECTION)
        result, status = service.run_visual_research(PAYLOAD, client)
        self.assertEqual((status, result["status"], client.calls), (200, "no_visual_references", []))

    def test_result_is_cached_so_email_reuses_it(self):
        client = FakeOpenAI(visual_selection=SELECTION)
        first, _ = service.run_visual_research(PAYLOAD, client)
        with patch("app.research.service.httpx.post",
                   return_value=httpx.Response(200, json={"email_sent": True, "email_reason": "Sent"})) as post:
            second, _ = service.run_visual_research({**PAYLOAD, "email": "a@b.co"}, client)
        self.assertEqual(client.names(), ["visual_selection"])   # ranked once
        self.assertEqual(self.fetch.call_count, 1)                # fetched once
        self.assertEqual(second["examples"], first["examples"])   # emailed what was shown
        self.assertEqual((second["email_sent"], second["email_reason"]), (True, "Sent"))
        sent = post.call_args.kwargs["json"]
        self.assertEqual(sent["examples"], first["examples"])
        self.assertEqual(sent["email"], "a@b.co")

    def test_invalid_email_is_reported_without_sending(self):
        with patch("app.research.service.httpx.post") as post:
            result, status = service.run_visual_research({**PAYLOAD, "email": "not-an-address"},
                                                         FakeOpenAI(visual_selection=SELECTION))
        post.assert_not_called()
        self.assertEqual((status, result["email_reason"]), (200, "Invalid email address"))

    def test_email_service_down_keeps_the_research(self):
        with patch("app.research.service.httpx.post", side_effect=httpx.ConnectError("refused")):
            result, status = service.run_visual_research({**PAYLOAD, "email": "a@b.co"},
                                                         FakeOpenAI(visual_selection=SELECTION))
        self.assertEqual(status, 200)
        self.assertEqual(result["status"], "completed")
        self.assertEqual((result["email_sent"], result["email_reason"]),
                         (False, "Email service unavailable"))

    def test_no_candidates_skips_the_model(self):
        self.fetch.side_effect = lambda urls: [Page(u, u, False, 404, error="HTTP 404") for u in urls]
        client = FakeOpenAI()
        result, status = service.run_visual_research(PAYLOAD, client)
        self.assertEqual((status, result["status"], result["examples"]), (200, "no_visual_references", []))
        self.assertEqual(client.calls, [])

    def test_ranking_failure_is_502_and_not_cached(self):
        result, status = service.run_visual_research(
            PAYLOAD, FakeOpenAI(visual_selection=RuntimeError("401")))
        self.assertEqual((status, result["status"]), (502, "ranking_error"))
        self.assertTrue(result["error"])
        ok, status = service.run_visual_research(PAYLOAD, FakeOpenAI(visual_selection=SELECTION))
        self.assertEqual((status, ok["status"]), (200, "completed"))

    def test_email_on_another_worker_reuses_the_research(self):
        """Two worker processes = two FileCache objects on the same directory."""
        worker_a = service.RESULT_CACHE
        worker_b = FileCache(worker_a.directory, ttl=3600)
        client = FakeOpenAI(visual_selection=SELECTION)
        first, _ = service.run_visual_research(PAYLOAD, client)
        with patch.object(service, "RESULT_CACHE", worker_b), \
                patch("app.research.service.httpx.post",
                      return_value=httpx.Response(200, json={"email_sent": True})) as post:
            second, _ = service.run_visual_research({**PAYLOAD, "email": "a@b.co"}, client)
        self.assertEqual(client.names(), ["visual_selection"])   # ranked once, on worker A
        self.assertEqual(post.call_args.kwargs["json"]["examples"], first["examples"])
        self.assertTrue(second["email_sent"])


KEY = "a" * 64


class FileCacheTests(unittest.TestCase):
    def setUp(self):
        self.cache = temp_cache(self)

    def test_round_trip_and_sharing(self):
        self.cache.put(KEY, {"examples": [1, 2]})
        other = FileCache(self.cache.directory, ttl=3600)
        self.assertEqual(other.get(KEY), {"examples": [1, 2]})

    def test_expired_entry_is_a_miss_and_removed(self):
        self.cache.put(KEY, {"x": 1})
        path = self.cache.directory / f"{KEY}.json"
        old = time.time() - 7200
        os.utime(path, (old, old))
        self.assertIsNone(self.cache.get(KEY))
        self.assertFalse(path.exists())

    def test_corrupt_or_missing_entry_is_a_miss(self):
        self.assertIsNone(self.cache.get(KEY))
        self.cache.directory.mkdir(parents=True, exist_ok=True)
        (self.cache.directory / f"{KEY}.json").write_text("{not json", encoding="utf-8")
        self.assertIsNone(self.cache.get(KEY))

    def test_keys_must_be_hashes_never_paths(self):
        with self.assertRaises(ValueError):
            self.cache.get("../../etc/passwd")

    def test_unwritable_directory_never_raises(self):
        blocker = self.cache.directory / "file-not-dir"
        self.cache.directory.mkdir(parents=True, exist_ok=True)
        blocker.write_text("x", encoding="utf-8")
        FileCache(blocker, ttl=3600).put(KEY, {"x": 1})     # mkdir fails: silently skipped

    def test_oldest_entries_are_pruned(self):
        cache = FileCache(self.cache.directory, ttl=3600, max_items=2)
        for i, key in enumerate(("1" * 64, "2" * 64, "3" * 64)):
            cache.put(key, {"i": i})
            path = cache.directory / f"{key}.json"
            os.utime(path, (time.time() - 100 + i, time.time() - 100 + i))
            cache._prune()
        self.assertEqual(sorted(p.stem[0] for p in cache.directory.glob("*.json")), ["2", "3"])
        self.assertEqual(list(cache.directory.glob("*.tmp")), [])


class EmailStatusTests(unittest.TestCase):
    def setUp(self):
        service._email_check.update(at=float("-inf"), available=False)
        self.addCleanup(service._email_check.update, at=float("-inf"), available=False)

    def test_asks_n8n_health_endpoint_and_caches_the_answer(self):
        with patch.dict(os.environ, {"N8N_VISUAL_RESEARCH_WEBHOOK_URL":
                                     "http://n8n.example:5678/webhook/product-design-visual-research"}), \
                patch("app.research.service.httpx.get", return_value=httpx.Response(200)) as get:
            self.assertTrue(service.email_service_available())
            self.assertTrue(service.email_service_available())
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0], "http://n8n.example:5678/healthz")

    def test_unreachable_or_unhealthy_means_unavailable(self):
        with patch("app.research.service.httpx.get", side_effect=httpx.ConnectError("refused")):
            self.assertFalse(service.email_service_available())
        service._email_check.update(at=float("-inf"))
        with patch("app.research.service.httpx.get", return_value=httpx.Response(503)):
            self.assertFalse(service.email_service_available())


if __name__ == "__main__":
    unittest.main()


class FetchTests(unittest.TestCase):
    """The real fetch code over httpx.MockTransport: no network."""

    def setUp(self):
        from app.research import fetch
        self.fetch = fetch
        fetch.PAGE_CACHE.clear()
        fetch.IMAGE_CACHE.clear()
        patch("app.security._resolve", return_value={"93.184.216.34"}).start()
        self.addCleanup(patch.stopall)

    def client(self, handler):
        return httpx.Client(transport=httpx.MockTransport(handler))

    def test_page_is_fetched_decoded_and_cached(self):
        calls = []

        def handler(request):
            calls.append(str(request.url))
            return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8"},
                                  content="<title>Héllo</title>".encode())
        with self.client(handler) as client:
            first = self.fetch.fetch_page("https://example.org/a", client)
            second = self.fetch.fetch_page("https://example.org/a", client)
        self.assertTrue(first.ok)
        self.assertIn("Héllo", first.html)
        self.assertIs(first, second)
        self.assertEqual(len(calls), 1)

    def test_redirects_are_followed_and_rechecked(self):
        def handler(request):
            if request.url.path == "/start":
                return httpx.Response(301, headers={"location": "/final"})
            if request.url.path == "/final":
                return httpx.Response(200, headers={"content-type": "text/html"}, content=b"ok")
            return httpx.Response(404)
        with self.client(handler) as client:
            page = self.fetch.fetch_page("https://example.org/start", client)
        self.assertTrue(page.ok)
        self.assertEqual(page.final_url, "https://example.org/final")

        def to_internal(request):
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/"})
        with self.client(to_internal) as client:
            blocked = self.fetch.fetch_page("https://example.org/evil", client)
        self.assertFalse(blocked.ok)
        self.assertEqual(blocked.error, "ValueError")

    def test_non_html_and_errors_are_not_ok(self):
        responses = {"/pdf": httpx.Response(200, headers={"content-type": "application/pdf"}),
                     "/gone": httpx.Response(404)}
        with self.client(lambda r: responses[r.url.path]) as client:
            self.assertFalse(self.fetch.fetch_page("https://example.org/pdf", client).ok)
            self.assertEqual(self.fetch.fetch_page("https://example.org/gone", client).status, 404)

    def test_oversized_page_is_truncated(self):
        big = b"<p>" + b"x" * (self.fetch.PAGE_LIMIT_BYTES + 10_000)
        with self.client(lambda r: httpx.Response(200, headers={"content-type": "text/html"},
                                                  content=big)) as client:
            page = self.fetch.fetch_page("https://example.org/big", client)
        self.assertLessEqual(len(page.html), self.fetch.PAGE_LIMIT_BYTES)

    def test_image_probe(self):
        def handler(request):
            self.assertEqual(request.headers.get("range"), "bytes=0-65535")
            kinds = {"/ok.png": ("image/png", 206, png(800, 500)),
                     "/icon.png": ("image/png", 200, png(96, 96)),
                     "/unknown.png": ("image/png", 200, b"\x89PNG"),
                     "/html": ("text/html", 200, b"<p>"), "/404.png": ("image/png", 404, b"")}
            ctype, code, body = kinds[request.url.path]
            return httpx.Response(code, headers={"content-type": ctype}, content=body)
        with self.client(handler) as client:
            self.assertTrue(self.fetch.image_available("https://cdn.example.org/ok.png", client))
            self.assertFalse(self.fetch.image_available("https://cdn.example.org/icon.png", client))
            self.assertTrue(self.fetch.image_available("https://cdn.example.org/unknown.png", client))
            self.assertFalse(self.fetch.image_available("https://cdn.example.org/html", client))
            self.assertFalse(self.fetch.image_available("https://cdn.example.org/404.png", client))

    def test_image_size_from_headers(self):
        size = self.fetch.image_size
        self.assertEqual(size(png(1200, 800)), (1200, 800))
        self.assertEqual(size(b"GIF89a" + struct.pack("<HH", 320, 200)), (320, 200))
        jpeg = (b"\xff\xd8\xff\xe1" + struct.pack(">H", 10) + b"Exif\x00\x00\x00\x00"
                + b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", 480, 640) + b"\x03" + b"\x00" * 9)
        self.assertEqual(size(jpeg), (640, 480))
        webp = b"RIFF\x00\x00\x00\x00WEBPVP8X" + b"\x00" * 8 + (999).to_bytes(3, "little") + (599).to_bytes(3, "little")
        self.assertEqual(size(webp), (1000, 600))
        self.assertEqual(size(b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 80">'), (120, 80))
        self.assertIsNone(size(b"not an image"))
