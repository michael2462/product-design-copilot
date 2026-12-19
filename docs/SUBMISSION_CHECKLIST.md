# Submission Checklist

Work top to bottom on submission day. Commands are PowerShell, run from the project
root with the virtual environment activated. Full detail in `RUNBOOK.md`.

Items marked `[x]` were **verified on 2026-09-16**; the evidence is noted beside each one.
Items left `[ ]` are manual steps that still need doing.

---

## BACKEND UPGRADE — re-verification 2026-12-19

The backend was reworked after the record below (see `docs/ENGINEERING_REPORT.md`).
What was re-verified against the new code, and what still needs a manual step:

- [x] New offline suite — `python -m unittest discover -s tests -t .`
  *(90/90 on the host; in the rebuilt image 87 pass and the 3 workflow-file checks skip, because `n8n/` is not copied into it)*
- [x] Legacy offline suites — `python -m unittest scripts.test_api scripts.test_visual_research_api scripts.test_metadata_retrieval_rules`
  *(19/19. Was 20: three rule tests covered the removed category filter and ranking
  bonuses and were replaced by two tests of the rank fusion that replaced them)*
- [x] `node --check app/static/app.js`
- [x] Live review test — `python -m scripts.test_api_live` *(5/5 PASS)*
- [x] Live retrieval — `python -m scripts.test_metadata_retrieval` *(4/4 PASS)*
- [x] Live visual research, no email — `scripts.test_visual_research_live` against the new code on port 5050
  *(4/4 PASS: no email, invalid email, missing issue → 400, empty `source_urls` → 400)*
- [x] Docker image builds with gunicorn and `constraints.txt`; `/health` 200, `/ready` 200
  (82 units), a live `/review` completed in 8.5 s *(verified in a temporary container on port 5055, then removed)*
- [x] Frontend against the new code — review, cited-first source chips, visual examples,
  email action and the details drawer ("Answer validated", "Searched for") rendered from
  live responses for completed, clarification and rejected questions *(headless DOM run)*
- [x] SSRF and limits over real HTTP — metadata IP, localhost, hex-encoded loopback and
  `file://` → 400; 70 KB body → 413; hostile `X-Request-ID` replaced
- [x] Diagrams regenerated — `docs/diagram_architecture.png`, `docs/langgraph_visualization.png` (7 nodes)
- [x] **Rebuild the running container** — `docker compose up -d --build api` *(`/ready` 200, 82 units)*
- [x] **Re-import the n8n workflow** — backed up the live workflow first
  (`~/.n8n/backups/product-design-visual-research.before-backend-upgrade.2026-12-19.json`),
  then imported, published and restarted per `RUNBOOK.md` section I. The file was missing the
  webhook's `webhookId` (n8n then answered "webhook not registered"); fixed and tested.
- [x] Real browser end-to-end on the container — completed review (5 sources, 4 examples,
  4 images), clarification, rejection, client-side email validation, no console errors, no
  obsolete drawer rows; with n8n stopped the button reads "Email unavailable" and is disabled
- [x] Shared research cache — 8 concurrent repeats served from the file cache in 4–14 ms, 0 model calls
- [ ] **One real email send** — the request reached n8n's send-only branch and stopped at
  Gmail: *The credential "Gmail account" needs to be reconnected.* No email was sent.
  Reconnect it in n8n (Credentials → Gmail account), then send one email from the UI
- [ ] Optional, only for `VISUAL_RESEARCH_ENGINE=n8n`: renew the OpenAI credential inside n8n
  *(the live workflow's ranking failed with "Authorization failed" while the `.env` key worked)*
- [x] Regenerate `docs/system_specification.pdf` after reviewing `system_specification.md`
- [x] Commit the upgrade *(branch `backend-upgrade`, not merged)*

---

## CODE

- [x] Flask starts — `python -m app.api` → `Running on http://127.0.0.1:5000`
  *(verified locally and as Docker container `pdc-api`)*
- [x] `/health` works — `curl http://127.0.0.1:5000/health` → `{"status":"ok"}`
  *(HTTP 200, local and container)*
- [x] `/review` works — returns `status: "completed"` with an `answer` and `sources`
  *(live test B: completed, 5 sources, 1 generation attempt)*
- [x] `/visual-research` works — returns `examples` (or a clean `no_visual_references`)
  *(live tests A, B, E: `completed`, 5 examples each)*
- [x] LangGraph works — `python -m app.graph.product_design_graph "How do I improve a 4-step checkout?"`
  *(real graph exercised by `test_api_live`: completed, needs_clarification and rejected paths)*
- [x] Qdrant contains 82 units — `curl http://localhost:6333/collections/product_design_knowledge` → `points_count: 82`
  *(82 points, status green, in the compose Qdrant volume)*
- [x] n8n workflow **Active** — toggle on at <http://localhost:5678>
  *(the production webhook answered every live request)*
- [x] Gmail credential works — one successful send, `email_sent: true`
  *(`email_sent: true`, `email_reason: "Sent"`; message confirmed in the recipient mailbox)*
- [x] Frontend loads — <http://127.0.0.1:5000/> shows the chat and the chip says **Connected**
  *(GET /, styles.css, app.js all HTTP 200 from the container)*
- [x] Full flow works — ask a question, review appears, visual examples appear automatically
  *(real browser against the container: 17/17 checks, see the verification record below)*

## TESTS

- [x] Offline tests pass (20) — `python -m unittest scripts.test_api scripts.test_visual_research_api scripts.test_metadata_retrieval_rules -v`
  *(host: 20/20; container: 20/20)*
- [x] Live review test — `python -m scripts.test_api_live`
  *(5/5 PASS)*
- [x] Live visual research — `python -m scripts.test_visual_research_live`
  *(5/5 PASS, including the real-email case)*
- [x] One email send verified (check the inbox, and the spam folder)
  *(delivered: subject "UX Visual Research - Progressive disclosure", labels SENT + INBOX)*
- [x] Docker build — `docker compose build`
  *(image `product-design-copilot-api` built, exit 0)*
- [x] Docker compose — `docker compose up -d` then `docker compose ps` shows both healthy
  *(`pdc-qdrant` healthy, `pdc-api` healthy; the API container reaches Qdrant at `qdrant:6333`)*

## FILES

- [x] `README.md` — entry point, links to all docs *(no broken relative links)*
- [x] `requirements.txt`
- [x] `Dockerfile`
- [x] `docker-compose.yml` *(`docker compose config` valid)*
- [x] `n8n/product-design-visual-research.json` — current export, credential names only
- [x] `docs/diagram_architecture.png`
- [x] `docs/langgraph_visualization.png`
- [x] `docs/system_specification.pdf` *(regenerated 2026-09-16 for the conversation flow, v1.1)*
- [x] `docs/CODE_GUIDE.md`
- [x] `docs/RUNBOOK.md`
- [x] `docs/ARCHITECTURE.md`
- [x] `docs/DEMO_GUIDE.md`
- [x] `docs/PROJECT_MAP.md`
- [x] `knowledge-base/` — 82 units, plus `ALL_KB_REVIEW.md`, `SOURCES.md`, `SCHEMA.md`

## SECURITY

- [x] `.env` is gitignored — `git check-ignore -v .env` prints a rule *(`.gitignore:2:.env`)*
- [x] `.env` is not tracked — `git ls-files .env` prints nothing
- [x] No API key in git *(pattern scan of every committed text file and the PDF: 0 hits)*
- [x] No Gmail secret in git — credentials live only in n8n's own store
- [x] No n8n API key in git — the workflow export contains credential **names** only
- [x] `.env.example` has empty placeholders, no real values

## GIT

- [x] Working tree reviewed — `git status` and `git diff` *(no `.env`, no runtime junk, no file over 500 KB)*
- [ ] Working tree clean after committing — confirm with `git status`
- [ ] Final commit created — confirm with `git log -1 --oneline`
- [ ] Optional: remote configured and pushed, if the submission requires a link

## SUBMISSION

- [ ] Zip or repository link prepared
- [ ] Project opens from a clean folder — copy elsewhere, `pip install -r requirements.txt`, follow `RUNBOOK.md`
- [ ] `.venv/`, `__pycache__/` and `qdrant_storage/` excluded from the zip
- [ ] Screenshots available — chat answer with sources, visual examples, n8n execution, email received
- [x] Demo question prepared — "My mobile signup flow has 7 steps and users often abandon it before completion. What should I improve?"
  *(used in the verified end-to-end run)*
- [ ] Backup demo result available — saved screenshots or JSON, in case the network fails

---

## Verification record — 2026-09-16

| Check | Result |
| --- | --- |
| `python -m scripts.test_api_live` | **PASS 5/5** — health; completed (1 attempt); needs_clarification; rejected; invalid body → 400 |
| `python -m scripts.test_visual_research_live <address>` | **PASS 5/5** — no email; invalid email; real email; missing issue → 400; empty `source_urls` → 400 |
| Real Gmail send | **PASS** — `email_sent: true`, `email_reason: "Sent"`, message present in the mailbox |
| `docker compose build` | **PASS** — exit 0 |
| `docker compose up -d` | **PASS** — both containers healthy; `/health` 200; Qdrant 200 from the host and from inside `pdc-api` |
| Frontend, real browser against the container | **PASS 17/17** — `/`, CSS and JS served and applied; progress text "Reviewing the UX…" then "Finding relevant visual examples…"; browser sent `POST /review` then `POST /visual-research` on its own, both 200; one user message and one assistant message holding review, 5 source chips, 5 visual examples and the secondary actions; no leftover progress text, no research form fields, no internal names visible; ≈16 s for the full turn |
| Offline tests | host **20/20**; container **20/20** |
| Pre-commit scan | no `.env`, no secrets, no runtime junk, no large binaries |

**Environment note.** Port 6333 can only be bound once. For the Docker verification the older
standalone `qdrant` container was stopped (not removed; its `qdrant_storage` volume is intact)
and the compose stack became the running setup. Its volume already held all 82 units. To go
back: `docker compose stop` then `docker start qdrant`.

---

## Fast pre-submission sweep

```powershell
python -m unittest discover -s tests -t .
python -m unittest scripts.test_api scripts.test_visual_research_api scripts.test_metadata_retrieval_rules
node --check app/static/app.js
python -c "import app.api, app.graph.product_design_graph, app.research.service, scripts.test_retrieval, scripts.test_rag_answer; print('imports OK')"
docker compose config --quiet; if ($?) { "compose valid" }
git status --short
git ls-files .env          # must print nothing
```
