"""python -m scripts.test_api_live (real graph, OpenAI and local Qdrant)."""

from app.api import create_app


def main():
    client = create_app().test_client()
    cases = [
        ("A", "GET", "/health", None, 200, "ok"),
        ("B", "POST", "/review", {"query": "My mobile signup flow has 7 steps and users abandon it. What should I improve?"}, 200, "completed"),
        ("C", "POST", "/review", {"query": "My screen feels wrong. What should I improve?"}, 200, "needs_clarification"),
        ("D", "POST", "/review", {"query": "Which crypto coin should I buy?"}, 200, "rejected"),
        ("E", "POST", "/review", {}, 400, None),
    ]
    failed = False
    for name, method, path, body, code, status in cases:
        response = client.open(path, method=method, json=body)
        data = response.get_json()
        try:
            assert response.status_code == code
            if status:
                assert data["status"] == status
            if name == "A":
                assert data == {"status": "ok"}
            elif name == "B":
                assert data["answer"] and len(data["sources"]) == 5
                assert 1 <= data["generation_attempts"] <= 2
                assert data["clarification_question"] is None
            elif name in ("C", "D"):
                assert data["generation_attempts"] == 0 and data["answer"] is None
                assert data["sources"] == []
                assert data["clarification_question"] if name == "C" else data["message"]
            else:
                assert data["error"]
            print(f"{name}: PASS; HTTP {response.status_code}; status={data.get('status')}; attempts={data.get('generation_attempts')}", flush=True)
            if name in ("B", "C", "D"):
                print((data.get("answer") or data.get("clarification_question") or data.get("message"))[:650], flush=True)
        except AssertionError:
            failed = True
            print(f"{name}: FAIL; HTTP {response.status_code}; status={data.get('status')}", flush=True)
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
