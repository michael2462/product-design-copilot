# Setting up Neon and Google sign-in

The one-time owner setup that turns on accounts. Everything here is free: two Neon
Free projects, two Google OAuth clients in one Google Cloud project, and the existing
Vercel Hobby project. This page records how it was set up on 2026-12-19 and how to
repeat it.

What each piece is for: Neon stores users, conversations and usage
([ACCOUNTS.md](ACCOUNTS.md)), and Google proves who is signing in. The app creates its
own tables on first start, so no SQL is needed.

**Rule: preview and production share nothing.** They have separate databases, separate
OAuth clients, and separate `SECRET_KEY` and `CRON_SECRET` values. A preview session
cookie is useless on production, and preview data never mixes with production data.

---

## 1. Neon (database): two projects

| | Production | Preview |
|---|---|---|
| Neon project | `pdc-production` | `pdc-preview` |
| Region | AWS US East 1 (N. Virginia) | AWS US East 1 (N. Virginia) |
| Postgres | 18 | 18 |
| Default branch | `production` | `production` |
| Vercel env | `DATABASE_URL` (Production) | `DATABASE_URL` (Preview) |

Using two projects instead of two branches of one project means a mistake in one can't
reach the other (for example, a branch reset or deleting the project).

The region is next to the Vercel function (iad1) and Qdrant Cloud.

To get the connection string, open **Connect** on the project dashboard:
* Database: `neondb`
* Role: `neondb_owner`
* **Connection pooling: on.** The host name then contains `-pooler`.

It looks like
`postgresql://neondb_owner:•••@ep-xxxx-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require`.
It contains the database password: keep it out of chat, files and logs.

## 2. Google Cloud (sign-in)

Project: **Product Design Copilot** (`product-design-copilot`).

* **Branding:**
  * App name: `Product Design Copilot`, with the owner's support email
  * Home page: `https://copilot.michaelsheinberg.com`
  * Privacy policy: `https://copilot.michaelsheinberg.com/privacy`
  * Authorized domains: `michaelsheinberg.com`, `product-design-copilot.vercel.app`,
    `product-design-copilot-preview.vercel.app`
  * No logo: a logo would require Google's brand verification.
* **Audience:** External, **In production** (published), so any Google account can
  sign in, not only test users. "Back to testing" reverses this.
* **Data access:** `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile`.
  All three are non-sensitive, so Google doesn't review the app and users see no
  "unverified app" screen.
* **Clients** (both are Web application clients with no JavaScript origins, because
  sign-in runs on the server):

  | Client | Redirect URIs | Vercel env |
  |---|---|---|
  | `Copilot production` | `https://copilot.michaelsheinberg.com/auth/callback`, `https://product-design-copilot.vercel.app/auth/callback` | Production |
  | `Copilot preview` | `https://product-design-copilot-preview.vercel.app/auth/callback` | Preview |

Google shows a new client secret only once. Copy it straight into Vercel (see below);
don't download it to disk.

**Rotating a secret:**
1. In the client, **Add secret**.
2. Copy it into Vercel with `npx vercel env update GOOGLE_CLIENT_SECRET <env>`.
3. Redeploy.
4. Then **Disable**, and later delete, the old secret.

Both secrets were rotated once on 2026-12-19. The old ones are disabled.

## 3. Vercel environment variables

| Variable | Preview | Production |
|---|---|---|
| `DATABASE_URL` | `pdc-preview` pooled string | `pdc-production` pooled string |
| `SECRET_KEY`, `CRON_SECRET` | random, own values | random, different values |
| `APP_BASE_URL` | `https://product-design-copilot-preview.vercel.app` | `https://copilot.michaelsheinberg.com` |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `Copilot preview` client | `Copilot production` client |
| `ADMIN_EMAILS` | owner's Google email | owner's Google email |

Quotas and the $5 monthly OpenAI budget stay at their defaults
([DEPLOYMENT.md](DEPLOYMENT.md), section 4.1).

**How values were entered:** each value was copied to the clipboard and piped into
`npx vercel env add NAME <env> --sensitive`, without being printed. Then the clipboard
was cleared. Random values were generated the same way.

Production variables are inert until the new version is promoted. The production
deployment that is live now predates accounts and ignores them.

## 4. Custom domain (Cloudflare)

In the `michaelsheinberg.com` zone there is one new record, and no other record was
changed:

| Type | Name | Target | Proxy |
|---|---|---|---|
| CNAME | `copilot` | `0a433b5acf39b12a.vercel-dns-017.com` | **DNS only** (grey cloud) |

Vercel issues the TLS certificate, so the record must not be proxied. The domain points
at the project's production deployment. Until the new version is promoted, it serves
the previous version (no sign-in, and `/privacy` returns 404).

## 5. Preview checks

1. Redeploy the preview (`npx vercel deploy`).
2. Point the alias at it:
   `npx vercel alias set <url> product-design-copilot-preview.vercel.app`.
3. Check `/ready` (`"database": true`) and `/me` (`"accounts_enabled": true`). Use
   `npx vercel curl /ready --deployment <url>` from PowerShell, because the preview is
   behind Vercel Authentication.
4. End-to-end checks with a real Google account:
   * sign in and sign out
   * a screenshot review with its score, then a follow-up
   * rename and delete a conversation
   * guest limits (2 reviews, 1 with a screenshot) and user limits (8 and 4)
   * consent on and off
   * `/admin` for the admin email, and 404 for anyone else
   * another user's conversation returns 404
   * delete the account

The preview is behind **Vercel Authentication**: only people signed in to the owner's
Vercel account can open it. This also covers the Google callback, because the browser
already holds the Vercel cookie. To let someone else try it, create a share link in
the deployment's **Share** menu.

Vercel runs cron jobs only for production, so the daily retention clean-up doesn't run
on the preview. The tests cover it, and it can be triggered by hand.

## 6. Production (only after the preview is approved)

All configuration is already in place. Promotion is the only step left:
1. `npx vercel deploy --prod`.
2. Check `/ready` and `/me` on `https://copilot.michaelsheinberg.com`.
3. Sign in once with a real account.

## Local development (optional)

Put `DATABASE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ADMIN_EMAILS` and
`SECRET_KEY` in `.env`, with `APP_BASE_URL=http://localhost:5000` and
`SESSION_COOKIE_SECURE=false`.
* Use a local Postgres or a separate Neon branch, never the preview or production
  database.
* Add `http://localhost:5000/auth/callback` to the preview client if you sign in
  locally.

See [RUNBOOK.md](RUNBOOK.md), section D.
