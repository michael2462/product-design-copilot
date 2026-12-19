# Setting up Neon and Google sign-in

The one-time owner setup that turns on accounts. Everything here is free: Neon Free
plan, a Google OAuth client, and the existing Vercel Hobby project. It takes about 20
minutes. The preview comes first. Production repeats the last steps with its own
values, and only after the preview is approved.

What each piece is for: Neon stores users, conversations and usage
([ACCOUNTS.md](ACCOUNTS.md)), and Google proves who is signing in. The app creates its
own tables on first start, so no SQL is needed.

---

## 1. Neon (database)

1. Sign up at **https://console.neon.tech** (the Free plan needs no card).
2. **Create project**:
   * Name: `product-design-copilot`
   * Postgres version: the default (17)
   * Region: **AWS US East 1 (N. Virginia)**, next to the Vercel function (iad1) and
     Qdrant Cloud
3. The project starts with one branch, `main`. That will be production.
   **Branches → New branch**: name `preview`, parent `main`. The preview deployment
   uses this one, so it never touches production data.
4. **Connect** (on the project dashboard):
   * Branch: **preview**
   * Database: `neondb`
   * Role: `neondb_owner`
   * **Connection pooling: on.** The host name then contains `-pooler`.

   Copy the connection string. It looks like:
   ```
   postgresql://neondb_owner:•••@ep-xxxx-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require
   ```
   Keep it private. It's the database password.

## 2. Google Cloud (sign-in)

1. Open **https://console.cloud.google.com**. Project picker → **New project**, name
   `Product Design Copilot`.
2. **Google Auth Platform** (APIs & Services → OAuth consent screen) → **Get started**:
   * App name `Product Design Copilot`, plus a support email
   * Audience: **External**
   * Contact email, then accept the policy → **Create**
3. **Audience** → leave the publishing status as **Testing** for the preview. Under
   **Test users**, add the Google accounts that will try the preview (yours first). In
   Testing, only these accounts can sign in. That is a useful guard for a preview.
4. **Data access** → Add scopes: `openid`, `.../auth/userinfo.email`,
   `.../auth/userinfo.profile`. All three are non-sensitive, so no Google review is
   needed.
5. **Clients → Create client**:
   * Application type: **Web application**
   * Name: `Copilot web`
   * Authorized JavaScript origins: leave empty (sign-in runs on the server)
   * **Authorized redirect URIs:**
     ```
     https://product-design-copilot-preview.vercel.app/auth/callback
     http://localhost:5000/auth/callback        (optional: local development)
     ```
   * **Create.** Copy the **Client ID** and **Client secret**. Download the JSON too:
     newer consoles show the secret only once.

## 3. Put the values into Vercel (Preview only)

Already set for Preview:
* `SECRET_KEY` and `CRON_SECRET`: random, generated without being displayed
* `APP_BASE_URL` = `https://product-design-copilot-preview.vercel.app`

Add the remaining four. Either use the dashboard (Project → Settings → Environment
Variables, tick **Preview only**), or run these in the project folder. Each command
asks for the value; paste it and press Enter.

```bash
npx vercel env add DATABASE_URL preview --sensitive          # Neon preview-branch pooled string
npx vercel env add GOOGLE_CLIENT_ID preview
npx vercel env add GOOGLE_CLIENT_SECRET preview --sensitive
npx vercel env add ADMIN_EMAILS preview                      # the Google email(s) that may open /admin
```

Don't paste these values into chat. Then tell Claude "setup done". The next steps are
Claude's.

## 4. What happens next (Claude)

1. Redeploy the preview (`npx vercel deploy`) and point
   `product-design-copilot-preview.vercel.app` at it.
2. Check `/ready`. It should report `"database": true`.
3. End-to-end checklist on the preview, with your test account:
   * sign in and sign out
   * a screenshot review with its score, then a follow-up
   * rename and delete a conversation
   * guest limits (2 reviews, 1 with a screenshot) and user limits (8 and 4)
   * consent on and off
   * `/admin` for the admin email, and 404 for anyone else
   * delete the account

The preview is behind **Vercel Authentication**: only people signed in to your Vercel
account can open it. This also covers the Google callback, because your browser
already holds the Vercel cookie. To let someone else try it, create a share link in
the deployment's **Share** menu.

Vercel runs cron jobs only for production, so the daily retention clean-up doesn't run
on the preview. The tests cover it, and it can be triggered by hand.

## 5. Production (only after you approve the preview)

Same steps with production values. Nothing here happens without your go-ahead.

* **Neon:** the `main` branch's pooled connection string goes in `DATABASE_URL` for
  **Production**.
* **Vercel Production:** a new `SECRET_KEY` and `CRON_SECRET` (never reuse the
  preview's), `APP_BASE_URL` set to the production origin, plus `GOOGLE_CLIENT_ID`,
  `GOOGLE_CLIENT_SECRET` and `ADMIN_EMAILS`.
* **Google:** add the production redirect URI, for example
  `https://product-design-copilot.vercel.app/auth/callback`. Then
  **Audience → Publish app**, so any Google account can sign in, not only test users.
  With only the three basic scopes there is no security review. Google may still ask
  to verify the app name and logo before showing them on the consent screen.
* **Custom domain:** `copilot.michaelsheinberg.com` doesn't resolve in public DNS
  today (checked 2026-12-19). Production answers at `product-design-copilot.vercel.app`.
  Adding the Cloudflare CNAME is a DNS change that needs your approval. If it's added,
  its `/auth/callback` must also be added as a redirect URI.

## Local development (optional)

Put the same four values plus `SECRET_KEY` in `.env`, with
`APP_BASE_URL=http://localhost:5000` and `SESSION_COOKIE_SECURE=false`. Use a third
Neon branch (for example `dev`) rather than `preview`. See [RUNBOOK.md](RUNBOOK.md),
section D.
