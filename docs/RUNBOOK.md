# Runbook

How to start this project from nothing, on **Windows with PowerShell**.

Follow the steps in order. Steps E, F and G only need to be done once; after that
your daily start-up is **Docker → n8n → Flask** (step 12 at the bottom).

---

## Prerequisites

| Need | Why | Check it |
| --- | --- | --- |
| Python 3.12 | runs the API, the graph and the scripts | `python --version` |
| Docker Desktop | runs Qdrant (the vector database) | `docker --version` |
| n8n (local) | runs the visual-research workflow | `npx n8n --version` |
| OpenAI API key | embeddings and all model calls | you have it in `.env` |
| Gmail credential inside n8n | sends the research email | configured in the n8n UI |

Docker Desktop must be **running**, not just installed (its whale icon should say
"Docker Desktop is running").

---

## A. Open the project folder

```powershell
cd "C:\Users\micha\OneDrive\שולחן העבודה\פיתוח AI\פרוייקט סיום"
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
pip install -r requirements.txt
```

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
| `N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS` | no | how long Flask waits for n8n before returning 504; defaults to 120 |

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

You should see 5 units with similarity scores. If this works, ingestion worked.

---

## I. Start n8n

In its **own terminal** (it keeps running):

```powershell
npx n8n
```

Open <http://localhost:5678>.

First time only:

1. **Import** `n8n/product-design-visual-research.json`
   (Workflows → ⋯ → Import from File).
2. **Attach credentials** — the export contains credential *names* only, never
   secrets:
   * `Rank with OpenAI` → your OpenAI credential
   * `Send Research Email` → your Gmail OAuth2 credential
3. **Activate** the workflow with the toggle at the top right.

The workflow **must be Active**. An inactive workflow only answers the test URL, not
the production webhook that Flask calls, and `/visual-research` will fail.

---

## J. Start Flask

```powershell
python -m app.api
```

Expected: `Running on http://127.0.0.1:5000`. Leave this terminal running.

(If you started the API in Docker with `docker compose up -d`, it is already serving
on port 5000 — do not start a second one.)

---

## K. Open the UI

<http://127.0.0.1:5000/>

You should see the Product Design Copilot chat screen with a status chip reading
**Connected**.

---

## L. Health check

```powershell
curl http://127.0.0.1:5000/health
```

Expected: `{"status":"ok"}`

---

## M. Test `/review`

```powershell
curl -Method POST http://127.0.0.1:5000/review `
  -ContentType "application/json" `
  -Body '{"query":"My mobile signup flow has 7 steps and users often abandon it. What should I improve?"}'
```

Expect `status: "completed"`, an `answer`, and a `sources` array. It takes roughly
10–30 seconds, because the graph makes several model calls.

---

## N. Test `/visual-research`

```powershell
curl -Method POST http://127.0.0.1:5000/visual-research `
  -ContentType "application/json" `
  -Body '{"issue":"Signup asks for too much upfront","principle":"Progressive disclosure","source_urls":["https://www.nngroup.com/articles/progressive-disclosure/"]}'
```

Expect `status`, `examples`, `email_sent: false`. Add `"email":"you@example.com"` to
send a real email.

Or just use the UI: ask a question and the visual research runs automatically.

---

## O. Run the automated tests

Offline — no API key, no Qdrant, no n8n (**20 tests**):

```powershell
python -m unittest scripts.test_api scripts.test_visual_research_api scripts.test_metadata_retrieval_rules -v
```

Live — needs the real services running:

```powershell
python -m scripts.test_api_live              # real graph: OpenAI + Qdrant
python -m scripts.test_metadata_retrieval    # real retrieval quality
python -m scripts.test_visual_research_live  # real Flask -> n8n
```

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
cd "C:\Users\micha\OneDrive\שולחן העבודה\פיתוח AI\פרוייקט סיום"
.venv\Scripts\Activate.ps1
docker compose up -d qdrant     # terminal 1
npx n8n                         # terminal 2 (leave running, workflow Active)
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
Billing or rate limit. Wait, or use a key with quota. The review makes several calls,
so a nearly-empty quota fails midway.

**`.env` missing**
`Copy-Item .env.example .env` and fill in `OPENAI_API_KEY`. Without it, ingestion,
retrieval and `/review` all stop with a clear error.

**`/visual-research` returns 502**
n8n is not reachable. Is `npx n8n` running on 5678? Is the workflow **Active**?
Open <http://localhost:5678> and check the executions list for a red run.

**`/visual-research` returns 504**
The workflow took longer than the timeout. Raise
`N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS`, or pass fewer `source_urls` — each URL is a
separate page fetch.

**The email never arrives**
Check the `Send Research Email` node's Gmail credential in n8n (OAuth2 tokens do
expire), then look at `email_sent` and `email_reason` in the response — the workflow
reports why. Also check the spam folder.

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
