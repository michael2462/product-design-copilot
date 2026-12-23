# Runbook

How to start this project from nothing, on **Windows with PowerShell**.

Follow the steps in order. Steps E, F and G only need to be done once; after that
your daily start-up is **Docker → (n8n) → Flask** (see "Daily start-up" at the bottom).
n8n is needed only to email the research.

---

## Prerequisites

| Need | Why | Check it |
| --- | --- | --- |
| Python 3.12 | runs the API, the graph and the scripts | `python --version` |
| Docker Desktop | runs Qdrant (the vector database) | `docker --version` |
| OpenAI API key | embeddings and all model calls | you have it in `.env` |
| n8n (local), optional | sends the research email | `npx n8n --version` |
| Gmail credential inside n8n, optional | the email itself | configured in the n8n UI |
| Node.js, optional | `node --check` on the UI script, and n8n | `node --version` |

Docker Desktop must be **running**, not just installed (its whale icon should say
"Docker Desktop is running").

---

## A. Open the project folder

```powershell
cd "<project folder>"
```

The folder name contains Hebrew characters. Always wrap the path in quotes.

---

## B. Virtual environment

Create it once:

```powershell
python -m venv .venv
```

Activate it in every new terminal:

```powershell
.venv\Scripts\Activate.ps1
```

You should see `(.venv)` at the start of the prompt. If PowerShell refuses to run the
script:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

---

## C. Install dependencies

```powershell
pip install -r requirements.txt -c constraints.txt
```

`constraints.txt` pins the exact versions the tests and evaluation ran on; drop
`-c constraints.txt` to take newer compatible versions instead.

---

## D. Environment variables

`.env.example` is the **template** and is committed to git.
`.env` is your **real file with the secret key** and is gitignored. Never commit it.

```powershell
Copy-Item .env.example .env
notepad .env
```

Fill in:

| Variable | Required | Meaning |
| --- | --- | --- |
| `OPENAI_API_KEY` | yes | your OpenAI key; used for embeddings and every model call |
| `QDRANT_URL` | no | where Qdrant is; defaults to `http://localhost:6333` |
| `N8N_VISUAL_RESEARCH_WEBHOOK_URL` | no | the workflow webhook; defaults to `http://localhost:5678/webhook/product-design-visual-research` |
| `N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS` | no | how long Flask waits for n8n; defaults to 120 |

Every other setting (chat model, timeouts, research engine, source allowlist, rate
limits) is optional and documented with its default in `.env.example`.

**Accounts (optional).** Sign-in, saved conversations and the admin dashboard need
`DATABASE_URL`, `SECRET_KEY`, `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Locally,
also set `APP_BASE_URL=http://localhost:5000` and `SESSION_COOKIE_SECURE=false`.
Without them the app runs guest-only. See [ACCOUNTS_SETUP.md](ACCOUNTS_SETUP.md).
A throwaway local Postgres works too:

```powershell
docker run -d --name pdc-pg -e POSTGRES_PASSWORD=pdc -p 127.0.0.1:55432:5432 postgres:17-alpine
# DATABASE_URL=postgresql://postgres:pdc@127.0.0.1:55432/postgres
```

The database tests run only when `TEST_DATABASE_URL` points at an empty database:
`$env:TEST_DATABASE_URL="postgresql://postgres:pdc@127.0.0.1:55432/postgres"`.

Verify the key is loaded without printing it:

```powershell
python -c "from dotenv import load_dotenv; import os; load_dotenv('.env'); print('key loaded:', bool(os.getenv('OPENAI_API_KEY')))"
```

---

## E. Start Qdrant (Docker)

Either the whole stack:

```powershell
docker compose up -d
```

or Qdrant alone, if you prefer to run Flask from the terminal:

```powershell
docker compose up -d qdrant
```

Verify it:

```powershell
docker compose ps
curl http://localhost:6333/collections
```

You should get JSON back. The dashboard is at <http://localhost:6333/dashboard>.

---

## F. Create the collection (first time only)

Ingestion deliberately never creates or reconfigures a collection — it only checks
one — so this runs exactly once:

```powershell
curl -Method PUT http://localhost:6333/collections/product_design_knowledge `
  -ContentType "application/json" `
  -Body '{"vectors":{"size":1536,"distance":"Cosine"}}'
```

If `curl` in your PowerShell is really `Invoke-WebRequest` and complains, use:

```powershell
Invoke-RestMethod -Method Put -Uri http://localhost:6333/collections/product_design_knowledge `
  -ContentType "application/json" `
  -Body '{"vectors":{"size":1536,"distance":"Cosine"}}'
```

Size **1536** and distance **Cosine** must match exactly, or retrieval refuses to run.

---

## G. Ingest the knowledge base

```powershell
python scripts/ingest_knowledge_base.py
```

A healthy run ends with:

```
Files discovered: 82
Files successfully embedded: 82
Points written to Qdrant (confirmed): 82
Skipped/failed files: 0
```

Re-running is safe — point ids come from file paths, so it updates in place instead
of duplicating. Re-run it whenever you edit `knowledge-base/`.

---

## H. Test retrieval (no answer generated)

```powershell
python scripts/test_retrieval.py "How can I improve a signup flow?"
```

You should see 5 units labelled `K1..K5` with scores, categories and sources. If this
works, ingestion worked. (This searches with the question alone; the full review
also searches with a query written by the triage step.)

---

## I. Start n8n (only for email)

Skip this step if you do not need "Email this research". Reviews and visual
references work without n8n.

In its **own terminal** (it keeps running):

```powershell
npx n8n
```

Open <http://localhost:5678>.

First time only:

1. **Import** `n8n/product-design-visual-research.json`
   (Workflows → ⋯ → Import from File). If an older version is already imported,
   import over it: the `Examples Supplied?` branch that email depends on is new.
2. **Attach credentials** — the export contains credential *names* only, never
   secrets:
   * `Send Research Email` → your Gmail OAuth2 credential
   * `Rank with OpenAI` → an OpenAI credential, only needed if you set
     `VISUAL_RESEARCH_ENGINE=n8n`
3. **Activate** the workflow with the toggle at the top right.

The workflow **must be Active**. An inactive workflow only answers the test URL, not
the production webhook that Flask calls.

**Updating an existing workflow from the command line** (what was used for the
upgrade; keeps the same workflow and its credential links). Stop n8n first, then:

```powershell
cd ~
# 1. back up what is there now
n8n export:workflow --id=<workflow id> --output="$HOME\.n8n\backups\visual-research.backup.json"
# 2. import the new version over it: give the file the same "id" as the live workflow
#    and the live credential ids (both are in the backup), then
n8n import:workflow --input=<that file>
# 3. import deactivates the workflow; publish it again, then start n8n
n8n publish:workflow --id=<workflow id>
npx n8n
```

`n8n list:workflow` shows the id. To roll back, import the backup file the same way.

Check that the webhook is registered **without sending anything**: post a body with no
`issue`; the workflow answers 400 `validation_error` before any research or email.

```powershell
curl.exe -s -X POST -H "Content-Type: application/json" -d '{\"principle\":\"x\",\"source_urls\":[\"https://www.nngroup.com/\"]}' http://localhost:5678/webhook/product-design-visual-research
```

The UI asks `GET /email-status` (n8n's `/healthz`, cached 30 s) and shows a disabled
**Email unavailable** button when n8n is down.

---

## J. Start Flask

```powershell
python -m app.api
```

Expected: `Running on http://127.0.0.1:5000`. Leave this terminal running. This is
Flask's development server, fine for local use; the Docker image serves the same app
with gunicorn.

(If you started the API in Docker with `docker compose up -d`, it is already serving
on port 5000 — do not start a second one. After pulling code changes, rebuild it:
`docker compose up -d --build api`.)

---

## K. Open the UI

<http://127.0.0.1:5000/>

You should see the Product Design Copilot chat screen with a status chip reading
**Connected**.

---

## L. Health check

```powershell
curl http://127.0.0.1:5000/health
curl http://127.0.0.1:5000/ready
```

Expected: `{"status":"ok"}`, then
`{"checks":{"knowledge_units":82,"openai_key":true,"qdrant":true},"status":"ready"}`.
`/ready` answers 503 with the failing check when the key is missing, Qdrant is down
or the collection is empty.

---

## M. Test `/review`

```powershell
curl -Method POST http://127.0.0.1:5000/review `
  -ContentType "application/json" `
  -Body '{"query":"My mobile signup flow has 7 steps and users often abandon it. What should I improve?"}'
```

Expect `status: "completed"`, an `answer`, and a `sources` array. It takes about
7–9 seconds (three model calls). The response carries an `X-Request-ID` header; the
Flask terminal prints one JSON line for the request with its duration, model calls,
tokens and cost.

---

## N. Test `/visual-research`

```powershell
curl -Method POST http://127.0.0.1:5000/visual-research `
  -ContentType "application/json" `
  -Body '{"issue":"Signup asks for too much upfront","principle":"Progressive disclosure","source_urls":["https://www.nngroup.com/articles/progressive-disclosure/"]}'
```

Expect `status`, `examples`, `email_sent: false` and
`email_reason: "No email provided"`. Add `"email":"you@example.com"` to send a real
email through n8n.

Or just use the UI: ask a question and the visual research runs automatically.

---

## O. Run the automated tests

Offline — no API key, no Qdrant, no n8n, no network:

```powershell
python -m unittest discover -s tests -t .                       # 90 tests
python -m unittest scripts.test_api scripts.test_visual_research_api scripts.test_metadata_retrieval_rules   # 19 legacy tests
node --check app/static/app.js
```

Live — needs the real services running:

```powershell
python -m scripts.test_api_live              # real graph: OpenAI + Qdrant
python -m scripts.test_metadata_retrieval    # real retrieval quality
python -m scripts.test_visual_research_live  # real Flask on :5000 -> research (no email unless you pass an address)
```

Quality and cost evaluation (real services, a few cents per run): see
`eval/README.md`.

---

## P. Stop everything cleanly

```powershell
# Flask and n8n: press Ctrl+C in their terminals

docker compose down          # stop containers, keep the ingested data
docker compose down -v       # also delete the Qdrant volume (you must re-ingest!)
```

Use `-v` only if you really want to wipe the knowledge base from Qdrant.

---

## Daily start-up (after the one-time setup)

```powershell
cd "<project folder>"
.venv\Scripts\Activate.ps1
docker compose up -d qdrant     # terminal 1
npx n8n                         # terminal 2, only for email (leave running, workflow Active)
python -m app.api               # terminal 3 (leave running)
# open http://127.0.0.1:5000/
```

---

## Common problems

**The UI says "Offline" / "not responding"**
Flask is not running. Start `python -m app.api` and check the terminal for a
traceback. The status chip is clickable to re-check.

**`docker: error during connect` / Docker commands hang**
Docker Desktop is not running, or WSL2 has not started. Open Docker Desktop, wait
for "running", then retry. If WSL is stuck: `wsl --shutdown`, then reopen Docker.

**Qdrant unavailable / connection refused on 6333**
`docker compose ps` — if `pdc-qdrant` is not up, run `docker compose up -d qdrant`.
Check <http://localhost:6333/collections>.

**`Cannot access Qdrant collection product_design_knowledge`**
The collection does not exist (or was wiped by `docker compose down -v`). Redo
step F, then step G.

**OpenAI 401 / "Unauthorized"**
The key in `.env` is wrong, expired or has a stray space. Re-paste it. Remember that
an OS environment variable of the same name **wins** over `.env`.

**OpenAI 429 / quota**
Billing or rate limit. Wait, or use a key with quota.

**HTTP 429 from the copilot itself**
The per-IP rate limit (20 reviews and 10 research requests a minute by default).
The `Retry-After` header says how long to wait. Raise or disable it with
`RATE_LIMIT_REVIEW_PER_MINUTE` / `RATE_LIMIT_VISUAL_RESEARCH_PER_MINUTE` (`0`
disables).

**HTTP 413**
The request body is over 64 KB. A question is limited to 4,000 characters.

**`.env` missing**
`Copy-Item .env.example .env` and fill in `OPENAI_API_KEY`. Without it, ingestion,
retrieval and `/review` all stop with a clear error.

**`/visual-research` returns 400 "must point to a public address/host"**
A source URL points at a private, loopback or internal address. That is the SSRF
protection working; only public http(s) pages can be researched.

**`/visual-research` returns 502 with `status: "ranking_error"`**
The ranking model call failed (key, quota or network). Check the Flask log line for
the exception type. With `VISUAL_RESEARCH_ENGINE=n8n`, the cause is usually the
**OpenAI credential inside n8n**, which is separate from `.env` and can go stale on
its own: open the failed execution in n8n and look at `Rank with OpenAI`.

**`/visual-research` returns 502 or 504 with `VISUAL_RESEARCH_ENGINE=n8n`**
n8n is not reachable or too slow. Is `npx n8n` running on 5678? Is the workflow
**Active**? Raise `N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS`, or pass fewer `source_urls`.

**The email never arrives**
Look at `email_reason` in the response first:
* `Email service unavailable` — n8n is not running, not Active, or failed; check its
  executions list. If the n8n log says `webhook "POST product-design-visual-research"
  is not registered` while the workflow shows Active, the imported file had no
  `webhookId` on its webhook node: use the current repo file (it has one).
* `Gmail send failed` — the workflow ran but Gmail refused. Open the execution in
  n8n; `The credential "Gmail account" needs to be reconnected` means the Google
  sign-in expired: Credentials → Gmail account → reconnect, then send again.
* `Invalid email address` — the address was rejected before anything was sent.
* `Sent` but nothing arrived — check the `Send Research Email` node's Gmail
  credential in n8n (OAuth2 tokens do expire) and the spam folder.

If the workflow runs the whole research instead of only sending, the imported
workflow is older than the code: re-import `n8n/product-design-visual-research.json`.

**Workflow inactive**
The webhook path only exists in production mode when the workflow is Active. If you
are testing from the n8n editor you must press "Execute workflow" first; Flask always
uses the production path, so just keep it Active.

**localhost differs between host and Docker**
Inside a container, `localhost` means the container itself. That is why
`docker-compose.yml` overrides `QDRANT_URL` to `http://qdrant:6333` and points n8n at
`http://host.docker.internal:5678/...`. If you run the API in Docker and n8n on the
host, do **not** set `localhost` for the webhook — override
`N8N_WEBHOOK_URL_FOR_CONTAINER` instead.
