# Production deployment: public demo

Live demo: **https://copilot.michaelsheinberg.com**
(also served at https://product-design-copilot.vercel.app)

This document covers how the public demo is hosted, how to deploy and roll it back,
what it costs, and how to keep it healthy. For a local installation see
[RUNBOOK.md](RUNBOOK.md).

---

## 1. Production architecture

```
Browser ──HTTPS──> Vercel edge (TLS, CDN, firewall)
                     │  X-Forwarded-For = real client IP
                     ▼
               Vercel Function, Container runtime (region iad1, Washington DC)
               the unchanged Dockerfile: gunicorn, 2 workers x 8 threads
               Flask API + LangGraph review graph + Python visual research
                     │                         │
                     ▼                         ▼
            Qdrant Cloud (free, AWS us-east-1)   OpenAI API
            - product_design_knowledge: 82 units  - gpt-4.1-mini (triage, generation,
            - pdc_usage: global daily counters      verification, image selection)
                                                  - text-embedding-3-small
            The visual research also fetches the cited source pages (12 allowed sites)
            and checks that the selected images load.
```

What is **not** deployed:

* **n8n.** In this project n8n only sends the "Email this research" message. On the
  public demo email is turned off (`EMAIL_ENABLED=false`). A public form that emails
  arbitrary addresses would be a spam relay, and hosting n8n would cost money for a
  minor feature. The UI shows a disabled "Email off in public demo" button, and the
  API refuses email requests with HTTP 403 before doing any work. Email keeps working
  in a local installation.
* **A self-hosted Qdrant container.** It is replaced by Qdrant Cloud, which has the
  same API. Only `QDRANT_URL` and `QDRANT_API_KEY` change.

## 2. Why this platform

| Option | Fit with this project | Cost | Verdict |
|---|---|---|---|
| **Vercel, Container runtime** | Builds the existing Dockerfile unchanged. HTTPS, custom domain, instant rollback, logs, firewall. Max request 300 s (reviews take 5–30 s). | Hobby plan: free. Has no billing, so it cannot produce a surprise bill; past the included usage it pauses. | **Chosen** |
| Vercel, Python runtime | Would need the app split into serverless entry points and static files moved to `public/`. | Free | More changes for no gain |
| Render web service | Runs the Dockerfile as-is, always on. | Free tier sleeps after 15 min (about 50 s cold start); Starter $7/month | **Fallback** if the beta runtime misbehaves |
| Railway / Fly.io | Run the Dockerfile as-is. | About $5/month minimum, card required | No advantage here |
| Cloudflare Workers / Containers | Workers cannot run this Python stack. Containers need the $5/month Workers plan and a rewrite of the entry point. | $5+/month | Most migration work |
| Google Cloud Run | Runs the Dockerfile, scales to zero. | Free tier, but needs a billing account and gcloud | Viable, more setup |

The Container runtime is in **beta**. If it ever becomes unreliable, the same image
deploys to Render unchanged: same Dockerfile, same environment variables, then point
the CNAME at Render.

Vector database: **Qdrant Cloud free tier** (1 GB RAM, 4 GB disk). The knowledge base
is 82 vectors of 1536 dimensions, a few MB. The tier needs a card on file but is not
charged. **A free cluster is suspended after one week without use** and deleted four
weeks after that. A daily Vercel cron job calls `/ready` (see `vercel.json`), which
queries the cluster, so it always counts as in use.

## 3. Abuse and spending protection

Five independent layers, from the outermost:

1. **Per-visitor rate limit**: 5 reviews and 3 visual researches per minute per IP
   (`RATE_LIMIT_*_PER_MINUTE`). `TRUST_PROXY_HEADERS=true` makes the app read the real
   client IP from Vercel's `X-Forwarded-For`; without it every visitor would share
   Vercel's address.
2. **Global daily cap** across all instances: 30 reviews (of which at most 10 with a
   screenshot) and 15 researches per UTC day (`DAILY_LIMIT_*`). Counters live in the `pdc_usage` Qdrant collection, so every
   instance shares them. Once a cap is reached the API answers 429 "The public demo
   has reached today's usage limit", with `Retry-After` set to UTC midnight.
3. **Input limits**: 4,000 characters per query, 64 KB per request body (4.4 MB on
   `/review` for one PNG/JPEG/WebP screenshot of at most 3 MB, checked by file
   signature), at most 6 source URLs. Invalid requests are rejected before they count
   or cost anything. Screenshots are processed in memory and never logged or stored.
4. **Outbound restrictions**: the server only fetches article pages from the 12 sites
   the knowledge base cites (`VISUAL_RESEARCH_ALLOWED_HOSTS`). Every URL and redirect is
   checked against private and internal addresses (SSRF protection). Image checks
   skip the site list, because images are served from CDNs, but keep the address
   checks.
5. **OpenAI hard ceiling**: the demo uses its own OpenAI project, "Product Design
   Copilot – public demo", whose key is used nowhere else. The project has a monthly
   spend limit of **$5** with **"Enforce a hard limit"** on, so OpenAI itself rejects
   requests past $5 (HTTP 429 `project_spend_limit_exceeded`). The app recognises that
   error and tells the visitor "This demo's monthly AI budget has been used up. It
   resets at the start of next month." instead of a generic failure. OpenAI notes
   enforcement is not instantaneous, so spend can exceed $5 by a few cents.

Measured cost: about **$0.003 per text review**, **$0.006 per screenshot review** and
$0.003 per visual research (gpt-4.1-mini, measured on 2026-12-19). The daily caps
(20 text + 10 screenshot reviews + 15 researches) allow about $0.17/day if someone
exhausted them every day, which the $5 hard limit still bounds at $5/month. That keeps a
single bad day from consuming the whole $5. Normal portfolio traffic costs cents.

Other protections: the API key and all credentials are server-side environment
variables only and never reach the browser. Provider errors are logged as exception
types only, and clients get a generic message. Security headers include a strict
Content-Security-Policy (scripts from this origin only; framing allowed only by
michaelsheinberg.com), `nosniff`, a referrer policy and a permissions policy.

## 4. Environment variables (Vercel → Project → Settings → Environment Variables)

| Variable | Production value | Secret |
|---|---|---|
| `OPENAI_API_KEY` | key of the dedicated OpenAI project ($5 hard limit) | **yes** |
| `QDRANT_URL` | `https://<cluster>.us-east-1-0.aws.cloud.qdrant.io:6333` | **yes** |
| `QDRANT_API_KEY` | Qdrant Cloud database API key | **yes** |
| `PORT` | `8080` (gunicorn binds `$PORT`; Vercel routes to it) | no |
| `TRUST_PROXY_HEADERS` | `true` | no |
| `EMAIL_ENABLED` | `false` | no |
| `DAILY_LIMIT_REVIEW` / `DAILY_LIMIT_VISUAL_RESEARCH` | `30` / `15` | no |
| `DAILY_LIMIT_REVIEW_IMAGE` | `10` (screenshot reviews, counted within the 30) | no |
| `RATE_LIMIT_REVIEW_PER_MINUTE` / `RATE_LIMIT_VISUAL_RESEARCH_PER_MINUTE` | `5` / `3` | no |
| `OPENAI_CHAT_MODEL` | `gpt-4.1-mini` | no |
| `VISUAL_RESEARCH_ENGINE` | `python` | no |
| `VISUAL_RESEARCH_ALLOWED_HOSTS` | `baymard.com,carbondesignsystem.com,design-system.service.gov.uk,developer.apple.com,experience.sap.com,microsoft.design,lawsofux.com,microsoft.com,material.io,nngroup.com,w3.org` | no |
| `N8N_VISUAL_RESEARCH_WEBHOOK_URL` | `http://127.0.0.1:9/email-disabled` (unused placeholder) | no |
| `RESEARCH_CACHE_DIR` | `/tmp/pdc-research-cache` | no |

Changing a variable takes effect on the next deployment (`vercel redeploy` or
`vercel deploy --prod`).

### 4.1 Accounts (optional; see [ACCOUNTS.md](ACCOUNTS.md))

Accounts turn on only when all four of `DATABASE_URL`, `SECRET_KEY`,
`GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are set. Otherwise the deployment
behaves as the guest-only demo. Setup steps: [ACCOUNTS_SETUP.md](ACCOUNTS_SETUP.md).

| Variable | Preview | Production | Secret |
|---|---|---|---|
| `DATABASE_URL` | Neon `preview` branch, pooled | Neon `main` branch, pooled | **yes** |
| `SECRET_KEY` | random, preview only | a different random value | **yes** |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | the Google web client | same client | secret: **yes** |
| `APP_BASE_URL` | `https://product-design-copilot-preview.vercel.app` | the production origin | no |
| `ADMIN_EMAILS` | owner's Google email | same | no |
| `CRON_SECRET` | random | a different random value | **yes** |
| `QUOTA_*`, `RETENTION_*_DAYS`, `MONTHLY_AI_BUDGET_USD` | defaults (2/1 guest, 8/4 user; 180/180/90 days; $5) | same | no |

With a database, the `DAILY_LIMIT_*` global caps are counted in Postgres. Each
database has its own counters, so the preview has separate caps. The OpenAI key, and
therefore the $5 hard limit, is shared by preview and production.

## 5. Deployment process

Prerequisites: Node.js (for `npx`), and the Vercel CLI logged in once with
`npx vercel login`. The folder is linked to the project in `.vercel/` (gitignored).

```bash
# 1. tests must pass
python -m unittest discover -s tests

# 2. preview deployment (its own URL, does not touch production)
npx vercel deploy

# 3. check the preview URL it prints: /health, /ready, one review, one research

# 4. promote to production
npx vercel deploy --prod          # or: npx vercel promote <preview-url>
```

What gets uploaded is controlled by `.vercelignore`, an allow-list: `app/`,
`scripts/`, `tests/`, `knowledge-base/`, the Dockerfile and the requirement files.
`.env`, `docs/`, `eval/` and `n8n/` never leave the machine. Vercel builds the image
remotely; no local Docker is needed.

Code is kept in the private GitHub repository `michael2462/product-design-copilot`
(branch `main`). Optional: `npx vercel git connect` to deploy automatically on every
push.

### Preview environment

The preview has a stable address, **https://product-design-copilot-preview.vercel.app**.
It's a `*.vercel.app` alias, so no DNS change is needed. Each new preview deployment
is pointed at it:

```bash
npx vercel deploy                                   # prints the preview URL
npx vercel alias set <preview-url> product-design-copilot-preview.vercel.app
npx vercel curl /ready --deployment <preview-url>   # passes Deployment Protection
```

* The preview uses the Preview environment variables, including the Neon `preview`
  branch, so it never touches production data.
* Vercel Authentication protects it: only members of the Vercel account can open it,
  unless a share link is created.
* Cron jobs don't run on previews.

### Re-indexing the knowledge base

Needed only when `knowledge-base/` changes. Run locally against the cloud cluster:

```bash
QDRANT_URL=<cloud url> QDRANT_API_KEY=<key> python scripts/ingest_knowledge_base.py --create-collection
# healthy summary: 82 / 82 / 82 / 0. Re-running is safe: point ids are stable (upsert).
```

Then `/ready` should report `"knowledge_units": 82`.

## 6. Custom domain

`copilot.michaelsheinberg.com` is attached to the Vercel project. DNS for
michaelsheinberg.com is on Cloudflare and stays there. A single record was added:

| Type | Name | Target | Proxy |
|---|---|---|---|
| CNAME | `copilot` | `0a433b5acf39b12a.vercel-dns-017.com` | **DNS only (grey cloud)** |

No other record was touched, so the portfolio site is unaffected.

> Checked 2026-12-19: `copilot.michaelsheinberg.com` does **not** resolve in public DNS
> (NXDOMAIN from 1.1.1.1). Production answers at `product-design-copilot.vercel.app`.
> Check the Cloudflare record before relying on the custom domain. The proxy must stay
off: Vercel issues and renews the TLS certificate itself and needs to see the traffic
directly.

## 7. Maintenance

| When | What |
|---|---|
| Anytime | `curl https://copilot.michaelsheinberg.com/ready` → `{"status":"ready", "checks": {"knowledge_units": 82, ...}}` |
| Weekly (optional) | Vercel dashboard → Logs: look for `review.failed`, `daily_budget.exhausted`, `visual_research.ranking_failed` |
| Monthly | OpenAI usage page for the demo project; Vercel → Usage (Hobby includes 4 h active CPU/month) |
| If `/ready` shows `qdrant: false` | Follow section 7.1 |
| Rotating a key | Create the new key, update the Vercel variable, `npx vercel redeploy <production-url>`, then revoke the old key |
| Dependency updates | Update `requirements.txt` and `constraints.txt`, run the tests, then a preview deploy before promoting |

### 7.1 Qdrant free tier: inactivity and recovery

**Policy.** Qdrant suspends a free cluster after **1 week without use** and deletes
it **4 weeks** after that unless it is reactivated. A suspended cluster serves no
requests; deletion cannot be undone.

**Prevention.** `vercel.json` schedules a daily Vercel cron job (06:17 UTC) that calls
`/ready`. `/ready` queries the knowledge-base collection and counts its points, so the
cluster is used every day even when nobody visits the demo. Qdrant does not document
exactly what counts as "use", so this is a strong safeguard, not a guarantee. Qdrant
also emails the account owner before suspending and deleting a cluster: do not filter
those emails out.

**Symptoms.** Reviews fail with "The knowledge base is temporarily unavailable. Please
try again in a few minutes." (HTTP 503), and `/ready` returns 503 with
`"qdrant": false`.

**Recovery A: cluster suspended (about 2 minutes, nothing is lost).**
1. Sign in at https://cloud.qdrant.io → Clusters → the demo cluster shows "Suspended".
2. Click **Reactivate** (CLI equivalent: `qcloud cluster unsuspend <cluster-id>`).
3. Wait until the status is "Healthy", then open `/ready`: it should show
   `"knowledge_units": 82`. No redeploy is needed: URL and key are unchanged.

**Recovery B: cluster deleted (about 10 minutes).**
1. Qdrant Cloud → Create cluster → **Free**, AWS `us-east-1`.
2. Cluster → API Keys → create a database key. Copy the cluster URL and the key.
3. Put them in the local `.env` as `QDRANT_CLOUD_URL` and `QDRANT_CLOUD_API_KEY`, then
   re-index the knowledge base into the new cluster (creates the collection, writes
   all 82 units, about 20 seconds and $0.001 of embeddings):
   ```bash
   QDRANT_URL=$QDRANT_CLOUD_URL QDRANT_API_KEY=$QDRANT_CLOUD_API_KEY \
       python scripts/ingest_knowledge_base.py --create-collection
   ```
   The healthy summary is 82 / 82 / 82 / 0.
4. Update `QDRANT_URL` and `QDRANT_API_KEY` in Vercel (Settings → Environment
   Variables), then `npx vercel redeploy <production-url>`.
5. Check `/ready` (`"knowledge_units": 82`) and run one review.

The daily usage counters (`pdc_usage`) are recreated automatically on the first
request.

Logs: one JSON line per request with status, duration, model calls, tokens and
estimated cost. Hobby keeps runtime logs for 1 hour.

## 8. Rollback

Every deployment is immutable and keeps its own URL.

```bash
npx vercel rollback                    # back to the previous production deployment
npx vercel rollback <deployment-url>   # back to a specific one
npx vercel ls                          # list deployments
```

The same is in the dashboard: Deployments → ⋯ → "Instant Rollback". A rollback takes
seconds, because nothing is rebuilt.

Emergency switches, each followed by a redeploy:
* Turn off screenshot reviews only: set `DAILY_LIMIT_REVIEW_IMAGE=1`.
* Stop all AI spending at once: set `DAILY_LIMIT_REVIEW=1` and `DAILY_LIMIT_VISUAL_RESEARCH=1`,
  or revoke the OpenAI key. The UI then shows a friendly error.
* Take the demo offline: Vercel dashboard → Project → Settings → General → "Pause
  Project", or turn on Deployment Protection for production.
* Leave the platform: deploy the same image to Render and point the CNAME there.

## 9. Recurring costs

| Item | Plan | Cost |
|---|---|---|
| Vercel | Hobby | $0 (non-commercial use; pauses instead of billing if limits are exceeded) |
| Qdrant Cloud | Free tier | $0 (card on file, not charged) |
| OpenAI | Dedicated project, **$5/month hard limit** | Cents per month at normal traffic; never more than $5 |
| Neon Postgres (accounts) | Free plan: 1 GB, 100 CU-hours/month, no overage billing | $0 |
| Google OAuth client | n/a | $0 |
| Domain | Existing michaelsheinberg.com | $0 extra |
| GitHub | Private repository | $0 |
| **Total** | | **≈ $0–1/month typical, $5/month maximum** |
