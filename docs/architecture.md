# Architecture

## Shape
One Python process. FastAPI renders HTML on the server with Jinja2; there is **no JavaScript**. ffmpeg cleans videos. Two setups, same code:
- **Local:** SQLite holds the data, a folder holds the media, sign-in links print in the terminal.
- **Online:** Supabase holds the data (Postgres, with row level security), the media (a private Storage bucket, served by 5-minute signed links) and sends sign-in links (Supabase Auth). The app runs on Render's free plan from the Dockerfile. Setting `SUPABASE_URL` switches it over; see [deploy.md](deploy.md).

```
lifed/
  app.py       routes, access checks, security headers
  config.py    settings (env vars) and limits
  models.py    tables
  media.py     photo and video cleaning
  songs.py     Spotify link check + one oEmbed lookup
  feeds.py     Letterboxd / Goodreads RSS
  templates/   pages (design system: docs/design-system.md)
  static/      lifed.css, the only stylesheet
tests/         29 tests: access, privacy, media, songs, feeds, design rules
```

## Data
- **Story**: one, owned by `LIFED_OWNER_EMAIL`. Title, byline, intro, private-link token, inline-songs setting.
- **Moment**: caption, chapter, shared or Only you, link, song, source (for imports), time.
- **Photo**: a photo, video or song cover file, by moment.
- **Grant**: an invited email.
- **Note**: one per guest per moment, seen only by the owner.
- **Feed / Imported**: connected RSS feeds and the ids already imported.
- **LoginToken / UserSession**: sign-in links and sessions, stored hashed.

## Who can see what
| Who | How they get in | Sees |
|---|---|---|
| Owner | Magic link to `LIFED_OWNER_EMAIL` | Everything, plus notes |
| Invited person | Magic link to their invited email | Shared moments; can leave notes |
| Private-link holder | `/v/{token}` | Shared moments; no notes |
| Anyone else | | The same "Not found" page for every address |

Removing a person or rotating the link takes effect on the next request. Media is served through the same checks as moments; there are no public file URLs.

## Security and privacy
- Sign-in links: single use, 15 minutes, stored as a hash, consumed by POST (so mail scanners that open links don't use them up). Only the owner and invited emails ever get one; the page says the same thing for every address. Rate-limited per email.
- Sessions: server-side, HttpOnly, SameSite=Lax, Secure when `LIFED_SECURE_COOKIES=1`. A CSRF token on every form.
- Headers: CSP `default-src 'self'; style-src 'self'; script-src 'none'` (frame-src for Spotify only on pages that need it), `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer`, frame-ancestors none. robots.txt disallows everything.
- Photos are re-encoded (EXIF, including GPS, removed). Videos are re-wrapped by ffmpeg with all metadata, chapters and location dropped; files are checked by content, not name.
- Outbound requests only at post or import time, only to allow-listed hosts, with size caps.

### Threat model, short
| Risk | Answer |
|---|---|
| A stranger guesses a URL | Random ids; identical 404 |
| Search engines | noindex + robots.txt; no public pages to crawl |
| A friend forwards the private link | Rotate it; the old one dies |
| Someone invited leaves your life | Remove them; their session stops working on the next page |
| Photo reveals where you live | Location removed on upload |
| Email account of a guest is compromised | Out of scope; same as any magic-link app |
| Server is taken | Locally, plain SQLite + files: encrypt the disk. Online, data is in Supabase; the Render service holds only the keys, in its environment |

## Running it
```
cp .env.example .env        # set LIFED_OWNER_EMAIL
make setup && make run      # http://localhost:8000
make test && make lint
```
Sign-in emails print to the console locally. Online, Supabase Auth sends them.

## Production
`render.yaml` (Render, free plan, Docker) and `supabase/migrations/0001_lifed.sql` (tables, row level security, private bucket). Steps and costs: [deploy.md](deploy.md). Export the database from Supabase now and then as your own backup.

## If a second owner ever matters
`own_story()` already looks up the story by owner email. Allow more owner emails, give each their own Story row, and keep every check as it is.
