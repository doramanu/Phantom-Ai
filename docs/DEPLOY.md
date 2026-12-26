# Deploying Phantom AI (free tiers)

Three free pieces: **Supabase** (database + login), **Render** (the
API, from its Dockerfile) and **Vercel** (the web app).

## 0. Try it locally in containers first

```bash
cd apps/api && uv run python -m app.setup     # asks for the keys and checks them
cd ../.. && docker compose up --build
```

Web: http://localhost:3000 - API docs: http://localhost:8000/docs

## 1. Supabase

The setup in step 0 prepares the database. After an update of Phantom, run it again: it says
if new tables are needed.
Then, after you know your web address (step 3), go to
**Authentication -> URL Configuration** and set *Site URL* to it
(for example `https://phantom-ai.vercel.app`). Add the same address with `/**` at the end
under *Redirect URLs*, so that the link for a forgotten password opens the right page.

## 2. API on Render

1. Push this repo to GitHub, then on https://render.com choose
   **New -> Blueprint** and pick the repo. It reads `render.yaml`.
2. Render asks for the secret values. Use the same ones as `apps/api/.env`:
   `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `GROQ_API_KEY`, `GEMINI_API_KEY`.
3. `CORS_ORIGINS` must be a JSON list holding your web address, e.g.
   `["https://phantom-ai.vercel.app"]`. (Add it after step 3 if you do not know it yet.)
4. Wait for the deploy; `https://<your-service>.onrender.com/health` should answer.

Free Render services sleep after about 15 minutes without traffic and take around
50 seconds to wake. Nothing is lost (all data is in Supabase). To avoid the first
slow request you can ping `/health` every 10 minutes from a free uptime monitor.

## 3. Web on Vercel

1. https://vercel.com -> **Add New Project** -> import the repo.
2. Set **Root Directory** to `apps/web`.
3. Add three environment variables:
   - `NEXT_PUBLIC_API_URL` = your Render URL (no trailing slash)
   - `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` (same as local)
4. Deploy, then put the Vercel address into Render's `CORS_ORIGINS` and Supabase's
   *Site URL* (steps 1 and 2).

## Safety checklist before sharing the link

- Never put `SUPABASE_SERVICE_ROLE_KEY` or the LLM keys anywhere except Render's secret
  settings.
- Reset the Supabase database password if it was ever committed. Phantom does not use it.
- The free LLM tiers have daily limits; anyone with an account can use them up.
  Keep sign-ups limited (Supabase -> Authentication -> disable sign-ups) if you
  share the link publicly, and create demo accounts yourself.

## Only the demo, without accounts or a server

The page `/demo` can also live on GitHub Pages, as plain files. It holds one recorded result, no
sign-in, no keys and no database. On the free plan the project has to be public for this.

1. On GitHub, open Settings > Pages and choose **GitHub Actions** as the source.
2. Open Settings > Secrets and variables > Actions > Variables, and add `DEMO_SITE` with the
   value `true`.
3. Open Actions > Demo site > **Run workflow**. After that it is renewed by itself when the web
   app changes.

The address is `https://YOUR-NAME.github.io/YOUR-PROJECT/`. To build the same files on your
computer: `cd apps/web && pnpm build:demo`. They are then in `apps/web/out`.
