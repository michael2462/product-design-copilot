"""python -m scripts.test_visual_research_live (real Flask over HTTP, real n8n workflow).

Requires: Flask running on 127.0.0.1:5000 and the active n8n workflow
"Product Design Copilot - Visual UX Research". Pass an address as argv[1] to
exercise the Gmail branch; omitted, the run stays send-free.
"""

import json
import sys

import httpx

BASE_URL = "http://127.0.0.1:5000"
SOURCE_URLS = [
    "https://www.nngroup.com/articles/progressive-disclosure/",
    "https://baymard.com/blog/checkout-flow-average-form-fields",
    "https://design-system.service.gov.uk/patterns/check-answers/",
]
ISSUE = "The signup flow asks for too much information upfront"
PRINCIPLE = "Progressive disclosure"


def call(body, timeout=240.0):
    return httpx.post(f"{BASE_URL}/visual-research", json=body, timeout=timeout)


def main():
    recipient = sys.argv[1] if len(sys.argv) > 1 else None
    base = {"issue": ISSUE, "principle": PRINCIPLE, "source_urls": SOURCE_URLS}
    cases = [
        ("A", "no email", base, 200, False, "No email provided"),
        ("B", "invalid email", {**base, "email": "not-an-address"}, 200, False, "Invalid email address"),
        ("C", "missing issue", {"principle": PRINCIPLE, "source_urls": SOURCE_URLS}, 400, None, None),
        ("D", "empty source_urls", {**base, "source_urls": []}, 400, None, None),
    ]
    if recipient:
        cases.insert(2, ("E", f"real email to {recipient}", {**base, "email": recipient}, 200, True, "Sent"))

    failed = False
    for name, label, body, code, email_sent, email_reason in cases:
        response = call(body)
        data = response.get_json() if hasattr(response, "get_json") else response.json()
        try:
            assert response.status_code == code, f"HTTP {response.status_code}"
            if code == 400:
                assert data["error"] and set(data) == {"error"}
            else:
                assert data["status"] in ("completed", "no_visual_references"), data["status"]
                assert data["issue"] == ISSUE and data["principle"] == PRINCIPLE
                assert data["topic"] == PRINCIPLE
                assert isinstance(data["examples"], list)
                assert data["email_sent"] is email_sent, data.get("email_reason")
                assert data["email_reason"] == email_reason, data.get("email_reason")
                for example in data["examples"]:
                    assert set(example) == {"source_title", "source_url", "visual_url",
                                            "why_relevant", "takeaway"}
                    assert example["source_url"] in SOURCE_URLS
            print(f"{name} ({label}): PASS; HTTP {response.status_code}; "
                  f"status={data.get('status')}; examples={len(data.get('examples', []))}; "
                  f"email_sent={data.get('email_sent')}; email_reason={data.get('email_reason')}", flush=True)
            if name == "A" and data.get("examples"):
                print(json.dumps(data["examples"][0], indent=2)[:800], flush=True)
        except AssertionError as exc:
            failed = True
            print(f"{name} ({label}): FAIL; HTTP {response.status_code}; {exc}", flush=True)
            print(json.dumps(data, indent=2)[:800], flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
