# Lifed

A private story for one person and the few people they choose.

You post photos, videos, a song and a few words. Moments sit in chapters and read top to bottom like a story. The people you invite sign in with a link sent to their email, read what you've shared, and can leave you a private note. Nobody else can find it, there's no search, no chat and nothing is counted. Once a year, **Your year** looks back on it.

## Run it
Needs Python 3.11+ and ffmpeg.
```
cp .env.example .env     # put your email in LIFED_OWNER_EMAIL
make setup
make run                 # http://localhost:8000
```
Locally, sign-in links print in the terminal. Online, Supabase sends them: see [docs/deploy.md](docs/deploy.md).

## Check it
```
make test    # 29 tests
make lint
```

## Docs
- [Product](docs/product.md): principles, non-goals, content and launch guide
- [Deploy: Supabase and Render](docs/deploy.md): what it costs and the steps that need your accounts
- [Design principles](docs/design-principles.md): the seven rules every screen is checked against, with sources
- [Design system](docs/design-system.md): tokens, components, what each page carries and why
- [Integrations](docs/integrations.md): what can be imported now, next, and never, with sources
- [Architecture](docs/architecture.md): data, access rules, security, threat model, production checklist
- [Audit](docs/audit.md): what changed from the prototype and the known gaps

## What's in the MVP
- One owner, invited viewers, magic-link sign-in, a private link you can rotate or turn off
- Photos (location removed) and videos (up to 2 per moment, metadata removed)
- Spotify song on a moment, with no Spotify request on view unless you turn the player on
- Letterboxd and Goodreads imports, arriving as moments only you can see
- Your year, per calendar year
- No JavaScript, no third-party requests while reading, noindex everywhere

Not deployed yet. `render.yaml` and `supabase/migrations/` are ready; the steps that need your accounts are in [docs/deploy.md](docs/deploy.md).
