# Put Lifed online: Supabase and Render

Lifed runs as one small web service on **Render** and keeps everything on **Supabase**: sign-in (Supabase Auth, magic links), the database (Postgres) and photos and videos (a private Storage bucket). Both are open source at the core and both have free plans that fit one person and a few friends.

## What it costs
| | Free plan | Catch on free | Paid |
|---|---|---|---|
| Supabase | 500 MB database, 1 GB file storage, 5 GB egress, 2 projects | Pauses after 1 week with no activity (you restore it from the dashboard). Built-in email sends only 2 emails an hour and only to members of your Supabase team. | Pro from $25 a month |
| Render | 750 free instance hours a month, enough for one service all month | Sleeps after 15 minutes without visitors; the next visit takes about a minute to wake it | Always on from $7 a month |

1 GB of storage is a few hundred phone photos or a handful of short videos. Lifed shrinks photos to 2400 px on the long side and keeps videos at their original quality.

## Steps (about 20 minutes)

### 1. Supabase project
1. Sign in at supabase.com and create a project: name `lifed`, region **Singapore** (next to the Render service), a strong database password (save it), Free plan.
2. **SQL editor**, New query: paste all of `supabase/migrations/0001_lifed.sql`, Run. This makes the tables, turns on row level security and creates the private `lifed-media` bucket.
3. Copy four values:
   - **Project URL** (Project Settings, API): `SUPABASE_URL`
   - **Publishable key** (or the legacy `anon` key): `SUPABASE_ANON_KEY`
   - **Secret key** (or the legacy `service_role` key): `SUPABASE_SERVICE_ROLE_KEY`. Keep it secret; it only ever goes into Render.
   - **Connect**, then **Session pooler** connection string, with your database password filled in: `LIFED_DATABASE_URL`. Use the pooler, not the direct connection: the direct one needs IPv6, which Render doesn't use.

### 2. Render service
1. Sign in at render.com with GitHub and let it see the `lifed` repo.
2. **New**, **Blueprint**, pick `Jappynathaniel/lifed`. Render reads `render.yaml`.
3. Fill in the five values it asks for: `LIFED_OWNER_EMAIL` (the email of your Supabase account, see the note on email below) and the four from step 1.3. Apply.
4. When the deploy is green, note the address, like `https://lifed-xxxx.onrender.com`.

### 3. Point Supabase sign-in at Render
1. Supabase, **Authentication**, **URL Configuration**: Site URL = your Render address. Add `https://<your address>/auth/confirm` to Redirect URLs.
2. Optional, once you have custom SMTP (free plans can't edit templates): **Authentication**, **Emails**, templates **Magic Link** and **Confirm signup**: replace the link in each with
   `{{ .SiteURL }}/auth/confirm?token_hash={{ .TokenHash }}&type=email`
   The link then opens a Lifed page with a Continue button, so email scanners that open links can't use it up.
   Without this step, Supabase's default link still works: it lands on the same Continue page.

### 4. Sign in
Open your Render address, enter your email, open the link, press Continue. You're on your story; **+ New** adds the first moment.

## Later: inviting your 2 or 3 friends
1. Email: Supabase's built-in email only reaches members of your Supabase team, at 2 emails an hour. Before inviting, set up a custom SMTP provider in **Authentication**, **Emails**, **SMTP settings**. Supabase lists Resend, AWS SES, Postmark, SendGrid, ZeptoMail and Brevo.
2. Render, your service, **Environment**: set `LIFED_SHARING` to `on`. Render redeploys.
3. Lifed, **Settings**, **Your people**: add their emails. Lifed doesn't email them; tell them to sign in at your address with that email.

## How access is enforced
- The Lifed server checks every request (owner, invited guest, private link, or nobody) and is covered by `tests/`.
- Row level security is a second lock on everything Supabase exposes through its own API: the public key reads nothing, and a signed-in Supabase user sees only what the owner shared with their email. `tests/test_supabase.py` checks this on Postgres in CI.
- Media is in a private bucket with no public access. After the server checks who's asking, it redirects to a signed link that works for 5 minutes.
- With `LIFED_SHARING=off`, only the owner can sign in; invites, friends' pages and the private link return Not found.
