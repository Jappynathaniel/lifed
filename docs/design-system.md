# Lifed design system (v2, photo first)

The rules behind these tokens are in [design-principles.md](design-principles.md). Every value lives in `lifed/static/lifed.css`; pages carry no inline styles (the CSP forbids them).

## What we took from the platforms, and what we left

| Source | Taken | Left out |
|---|---|---|
| Instagram's 2022 visual refresh ("content-forward", the gradient kept for meaningful moments like Story rings and Create) | Content is the loudest thing on screen. One accent colour, kept for one meaning. Create is the single primary action. | Feeds, counts, profiles, discovery, the gradient itself. |
| Meta's design-systems work (tokens instead of hard-coded values, shared components with accessibility built in) | Every value is a token in `lifed/static/lifed.css`. Components carry focus, touch size and dark mode by default, not per page. | A component library for many products: Lifed has one product and ~12 components. |
| Material 3 | Colour *roles* instead of raw colours (`--color-ink`, not `#17161c`). Type roles (display, title, caption, body, label). Larger radius on containers than on content. | Elevation levels, dynamic colour, motion system. |

Sources: about.instagram.com (Instagram brand refresh, 2022); engineering.fb.com and design.facebook.com writing on design systems at Meta; m3.material.io (color roles, typography, shape).


## Tokens

### Colour roles
Greys do the work; the photos bring the colour.

| Token | Light | Dark | Role |
|---|---|---|---|
| `--bg` | #ffffff | #000000 | Page |
| `--ink` | #111111 | #f5f5f5 | Text and the one filled button (18.9:1) |
| `--muted` | #6b6b6b | #a3a3a3 | Dates, help, labels (5.3:1 on white, 4.8:1 on field, 8.3:1 on black) |
| `--hairline` | #ececec | #262626 | The only divider |
| `--field` | #f3f3f3 | #161616 | Inputs, pills, the backdrop behind media while it loads |
| `--danger` | #d1242f | #ff6b6b | Text of buttons that remove something (5.2:1, 7.6:1) |
| `--mark` | #ffc531 | same | The dot in the wordmark. Nowhere else. |

### Type
One family: the system sans (San Francisco on Apple, Segoe on Windows, Inter or Roboto elsewhere). Two weights, 400 and 600.

| Token | Size | Used for |
|---|---|---|
| `--t-meta` | 13px | Dates, "via Letterboxd", help text, the 1/3 count |
| `--t-ui` | 15px | Labels, buttons, the song row, the intro |
| `--t-body` | 17px | Captions: the person's own words |
| `--t-title` | 22px | Story title, chapter titles, page titles |
| (exception) | 56px | The year on Your year, over its photo |

### Space and shape
4px grid: 4, 8, 12, 16, 24, 32, 48, 64. One reading column, 470px max. Touch targets 44px. Radius 10px on inputs and buttons, 0 on media.

## Components
- **Bar**: wordmark left. Owner: "+ New", "Settings". Guest: "Sign out". Link visitor: "Private link". Sticky, translucent, one hairline.
- **Profile**: title (22/600), byline (15 grey), intro (15), Your year pills.
- **Chapter**: "Chapter 2" (13 grey) over the title (22/600), 48px above.
- **Moment**: media, then meta line, caption, song, link, notes.
  - **Media**: full width. One photo keeps its shape up to 75% of the screen height; several photos are a sideways swipe at 4:5, each with a "1/3" count. Videos have controls and never autoplay.
  - **Meta line**: date · source · "Only you" (ink, 600, the one emphasis on a private moment) · "···" for the owner's tools.
  - **Song**: 44px cover, title, "Spotify". Or Spotify's player when the owner turns it on.
  - **Notes**: a quote with a 2px hairline at the left, the sender's email in 13 grey above each.
- **Forms**: label (15/600) with help (13 grey) inside it, field on `--field`, one filled button per form.
- **List rows**: 52px, hairline between, the action as text at the right.
- **Year hero**: full photo at 4:5 with a bottom scrim, "Your year" and the year in white.
- **Grid**: three across, 2px gaps, square crops, always a full row.

## What each page carries
| Page | Who | Carries | Left out on purpose |
|---|---|---|---|
| Home `/me` | Owner | Bar, profile, story | Forms, settings, counts |
| New `/me/new` | Owner | One form | Everything else |
| Settings `/me/settings` | Owner | People, private link, activity, story details, sign out | Analytics, "seen by" |
| Story `/s/{id}` | Invited guest | Bar, profile, shared story, note forms | Who else is invited |
| Link `/v/{token}` | Anyone with the link | Profile, shared story | Notes, sign-in |
| Your year | Owner, guest or link | Hero, grid, bookends, chapters, alongside | Rankings, percentages, streaks |
| Sign in `/` | Anyone | One field | Any sign of who is on the list |
| Not found | Anyone without access | One line | Any difference between missing and private |

## Voice
Plain, warm, short. Talk to the owner as "you" and about the owner by their byline. Say what will happen ("A new link stops the old one working"), never how the system works. No numbers about people: no views, no likes, no "3 people saw this".

## Accessibility checklist
- Every field has a label; help text sits inside the label so screen readers read it.
- Focus ring on every interactive element (`:focus-visible`).
- 44px targets, AA contrast in light and dark.
- No information by colour alone: "Only you" is a word, not just a weight.
- Videos never autoplay; `playsinline` and `preload="metadata"` keep mobile data low.
