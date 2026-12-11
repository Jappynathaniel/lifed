# Integrations: what Lifed can bring in

Rule for every integration: **anything imported arrives as an "Only you" moment.** Nothing reaches your people until you choose it. Lifed only reads; it never posts anywhere.

"Checked" means the official docs or terms were read for this project (Dec 2026). "From memory" means not re-checked; confirm before building.

## Built now

| Source | How | Needs | Status |
|---|---|---|---|
| **Spotify song on a moment** | Paste a track link. Lifed calls Spotify's public oEmbed once when you post, for the title and cover. Viewing makes no Spotify request unless you turn on the inline player. | Nothing: no key, no account | Checked: developer.spotify.com/documentation/embeds/reference/oembed (no artist field in oEmbed, so the card shows the title only) |
| **Letterboxd** | Your public RSS feed (`letterboxd.com/<you>/rss/`) | Nothing | Checked: the API is by request only and not for personal projects; RSS is public |
| **Goodreads** | Your shelf RSS feed | Nothing | From memory: API closed to new keys since 2020; RSS still published |

Both feeds are tested against stand-in feeds only; the sandbox couldn't reach the real sites.

## Next, in this order

| Source | Why it fits | API | Auth | Status |
|---|---|---|---|---|
| **Google Photos (Picker)** | Pick a few photos from your library straight into a moment | developers.google.com/photos/picker | Google OAuth, you pick each time | Checked: the Library API lost broad read access on 31 Mar 2025; the Picker API is the supported way |
| **Last.fm** | The year's soundtrack without the Spotify API | last.fm/api/show/user.getRecentTracks | Free API key, public profile | Checked docs page |
| **Strava → GPX upload** | A run or ride as a moment with a route | Upload the GPX file you export from Strava | None | Checked: Strava's API terms don't allow showing your data to other people, so the API is out; your own exported file is fine |
| **Trakt** | Shows and films you watched | trakt.docs.apiary.io | OAuth app (free) | API docs found; app terms not checked |
| **Lichess** | Games you're proud of | lichess.org/api | Public, token optional | Checked docs |
| **Steam** | Games you played this year | partner.steamgames.com/doc/webapi/IPlayerService | Free Web API key; profile must be public | Checked docs |

## Possible, lower value

| Source | Note | Status |
|---|---|---|
| Chess.com | Public JSON API for games | From memory |
| GitHub | Public events for a "things I built" chapter | From memory |

## Not viable

| Source | Why | Status |
|---|---|---|
| Spotify listening history | Development-mode apps need Premium and allow 5 users; extended access is for companies | Checked |
| Strava API | Terms forbid showing data to anyone but the athlete | Checked |
| Google Fit | Shut down | Checked |
| Apple Health, Garmin | Apple Health has no web API (needs an iPhone app); Garmin's API is for approved business partners | From memory |
| Instagram | No API for reading your own posts into another app for personal use | From memory |

## How a new integration is added
1. Add a fetcher that returns items `{title, when, link, image?}`. Allow-list its host; cap the response size.
2. Store each item with a unique source id so re-checking never duplicates.
3. Save it as an "Only you" moment with `source="<Name>"`. The "via <Name>" tag and "Your year" sections come for free.
4. Add a test with a stand-in response. Never call the live service in tests.
