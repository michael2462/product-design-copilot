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
2. **Global daily cap** across all instances: 150 reviews and 75 researches per UTC day
   (`DAILY_LIMIT_*`). Counters live in the `pdc_usage` Qdrant collection, so every
   instance shares them. Once a cap is reached the API answers 429 "The public demo
   has reached today's usage limit", with `Retry-After` set to UTC midnight.
3. **Input limits**: 4,000 characters per query, 64 KB per request body, at most
   6 source URLs. Invalid requests are rejected before they count or cost anything.
4. **Outbound restrictions**: the server only fetches article pages from the 12 sites
   the knowledge base cites (`VISUAL_RESEARCH_ALLOWED_HOSTS`). Every URL and redirect is
   checked against private and internal addresses (SSRF protection). Image checks
   skip the site list, because images are served from CDNs, but keep the address
   checks.
5. **OpenAI hard ceiling**: a dedicated OpenAI project key with a monthly budget, and
   prepaid credits with auto-recharge off.

Measured cost: about **$0.003 per review** and a similar amount per visual research
(gpt-4.1-mini, measured on 2026-12-19). At the daily caps the worst case is about
$0.60/day, roughly $18/month, if someone exhausted the caps every day. Normal portfolio
traffic costs cents.

Other protections: the API key and all credentials are server-side environment
variables only and never reach the browser. Provider errors are logged as exception
types only, and clients get a generic message. Security headers include a strict
Content-Security-Policy (scripts from this origin only; framing allowed only by
michaelsheinberg.com), `nosniff`, a referrer policy and a permissions policy.

## 4. Environment variables (Vercel → Project → Settings → Environment Variables)

| Variable | Production value | Secret |
|---|---|---|
| `OPENAI_API_KEY` | key of the dedicated OpenAI project | **yes** |
| `QDRANT_URL` | `https://<cluster>.us-east-1-0.aws.cloud.qdrant.io:6333` | **yes** |
| `QDRANT_API_KEY` | Qdrant Cloud database API key | **yes** |
| `PORT` | `8080` (gunicorn binds `$PORT`; Vercel routes to it) | no |
| `TRUST_PROXY_HEADERS` | `true` | no |
| `EMAIL_ENABLED` | `false` | no |
| `DAILY_LIMIT_REVIEW` / `DAILY_LIMIT_VISUAL_RESEARCH` | `150` / `75` | no |
| `RATE_LIMIT_REVIEW_PER_MINUTE` / `RATE_LIMIT_VISUAL_RESEARCH_PER_MINUTE` | `5` / `3` | no |
| `OPENAI_CHAT_MODEL` | `gpt-4.1-mini` | no |
| `VISUAL_RESEARCH_ENGINE` | `python` | no |
| `VISUAL_RESEARCH_ALLOWED_HOSTS` | `baymard.com,carbondesignsystem.com,design-system.service.gov.uk,developer.apple.com,experience.sap.com,microsoft.design,lawsofux.com,microsoft.com,material.io,nngroup.com,w3.org` | no |
| `N8N_VISUAL_RESEARCH_WEBHOOK_URL` | `http://127.0.0.1:9/email-disabled` (unused placeholder) | no |
| `RESEARCH_CACHE_DIR` | `/tmp/pdc-research-cache` | no |

Changing a variable takes effect on the next deployment (`vercel redeploy` or
`vercel deploy --prod`).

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

No other record was touched, so the portfolio site is unaffected. The proxy must stay
off: Vercel issues and renews the TLS certificate itself and needs to see the traffic
directly.

## 7. Maintenance

| When | What |
|---|---|
| Anytime | `curl https://copilot.michaelsheinberg.com/ready` → `{"status":"ready", "checks": {"knowledge_units": 82, ...}}` |
| Weekly (optional) | Vercel dashboard → Logs: look for `review.failed`, `daily_budget.exhausted`, `visual_research.ranking_failed` |
| Monthly | OpenAI usage page for the demo project; Vercel → Usage (Hobby includes 4 h active CPU/month) |
| If `/ready` shows `qdrant: false` | Qdrant Cloud console → cluster suspended? Reactivate it. If it was deleted, create a new free cluster, re-index (section 5), update `QDRANT_URL` / `QDRANT_API_KEY`, redeploy |
| Rotating a key | Create the new key, update the Vercel variable, `npx vercel redeploy <production-url>`, then revoke the old key |
| Dependency updates | Update `requirements.txt` and `constraints.txt`, run the tests, then a preview deploy before promoting |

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
| OpenAI | Pay as you go, dedicated project | Cents per month at normal traffic; at most about $18/month at the daily caps, below the project budget |
| Domain | Existing michaelsheinberg.com | $0 extra |
| GitHub | Private repository | $0 |
| **Total** | | **≈ $0–1/month typical** |
