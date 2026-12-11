# Lifed design system

One rule decides every element: **it must answer "who sees this, and what does it let them do here?"**
If it can't, it isn't on the page. The story is the interface; the app is the frame around it.

## What we took from the platforms, and what we left

| Source | Taken | Left out |
|---|---|---|
| Instagram's 2022 visual refresh ("content-forward", the gradient kept for meaningful moments like Story rings and Create) | Content is the loudest thing on screen. One accent colour, kept for one meaning. Create is the single primary action. | Feeds, counts, profiles, discovery, the gradient itself. |
| Meta's design-systems work (tokens instead of hard-coded values, shared components with accessibility built in) | Every value is a token in `lifed/static/lifed.css`. Components carry focus, touch size and dark mode by default, not per page. | A component library for many products: Lifed has one product and ~12 components. |
| Material 3 | Colour *roles* instead of raw colours (`--color-ink`, not `#17161c`). Type roles (display, title, caption, body, label). Larger radius on containers than on content. | Elevation levels, dynamic colour, motion system. |

Sources: about.instagram.com (Instagram brand refresh, 2022); engineering.fb.com and design.facebook.com writing on design systems at Meta; m3.material.io (color roles, typography, shape).

## Tokens

### Colour roles
Each colour means one thing. Don't reuse a role for decoration.

| Token | Means | Used on |
|---|---|---|
| `--color-cover` (sunflower) | **Whose story this is.** Identity. | The cover only. Never a button. |
| `--color-ink` | Text, and **the one primary action** per screen | Body text, primary button |
| `--color-time` (coral) | **When.** | Dates, chapter numbers |
| `--color-danger` | **This removes something.** | Delete, Remove, Turn off, Disconnect |
| `--color-ink-muted` | The app talking, not the person | Help text, settings descriptions |
| `--color-surface` | **Owner's tools / private replies** | Composer, settings panels, notes, song cards |
| `--color-line` | Structure | Field borders, list dividers, the dashed "Only you" frame |
| `--color-media-mat` + `--shadow-print` | **A memory.** A printed photo. | Photo and video frames only. The only shadow in the app. |

Contrast (checked): muted text 6.6:1 and coral 5.9:1 on white, ink on sunflower 12.4:1; in dark mode muted 7.9:1, coral 8.2:1. All pass AA for body text. Dark mode swaps every role in one block; no component has its own dark rules.

### Type
Two voices, so a reader always knows who is speaking.
- `--font-voice` (book serif): **the person's words**: titles, captions, chapter names, notes.
- `--font-app` (system sans): **the app's words**: labels, buttons, help.

System fonts only. No web-font request means no third party sees a visit, and the CSP stays `style-src 'self'`.

Scale: display (cover title) → title (chapter, page heading) → caption (moments, 19px) → body (16px) → label (14px).

### Space, shape, motion
- 4px scale: 4 8 12 16 24 32 48 72. Chapters get 72px above them: a chapter break should feel like turning a page.
- Radius: 4px on media (a print), 12px on fields, 16px on panels, pill on buttons and tags.
- Motion: a 150ms opacity change on press. Nothing animates on its own. `prefers-reduced-motion` turns even that off.
- Touch targets: 44px minimum (`--tap`).

## Components

| Component | Job | Where | States |
|---|---|---|---|
| **Bar** | Where you are, and your one way out | Every page | Owner: Lifed → home, "Your people", Sign out. Guest: Sign out. Private link: "Opened with a private link", nothing to press. |
| **Cover** | Whose story this is | Story, Your year, sign-in | Title, byline, intro, links to each "Your year" |
| **Chapter** | Where in time we are | Story, Your year | Number in coral + name in serif |
| **Moment** | One thing that happened | Story | Shared · **Only you** (dashed frame + tag, owner only) · Imported (tag "via Letterboxd") |
| **Frame** | The photos/videos of a moment, as a print | Moment | 1 item: natural shape. 2: side by side. 3–6: square grid. Video plays inline, no autoplay. |
| **Song card** | What was playing | Moment | Cover + title + "Play on Spotify" (default, Spotify sees nothing) · Inline player (owner opted in) |
| **Note** | One private line back to the owner | Moment (guest writes, owner reads) | Guest: folded "Leave a note" → open with their note. Owner: list under the moment. Never a count, never a reply. |
| **Composer** | Add a moment: the one primary action of the owner's home | Owner home only | Folded "+ Add a moment" so the story stays first |
| **Change this moment** | Share/unshare, delete | Owner, under each moment | Folded; delete in danger role |
| **Panel** | One owner setting | Owner home only | Your people · Private link · Your activity · Your cover |
| **Strip** | The year at a glance | Your year | Up to 6 photos |
| **End line** | Tells you you've reached the end, so there's no infinite scroll | Story, Your year | "That's the story so far." |

Buttons: **primary** (ink, filled): one per screen. **secondary** (outlined): everything else that adds or changes. **danger** (outlined, danger text): anything that removes. **link**: Sign out.

## What each page carries

| Page | Who | Carries | Deliberately missing |
|---|---|---|---|
| Owner home `/me` | Owner | Bar, cover, composer, story, notes, 4 settings panels | Counts, analytics, "seen by" |
| Story `/s/{id}` | Invited person | Bar, cover, story, note form | Anything to manage, other viewers, who else is invited |
| Private link `/v/{token}` | Anyone holding the link | Link bar, cover, shared story | Notes, sign-in, any way to find more |
| Your year | All three | Cover with the year, strip, chapters, soundtrack, imports, first/last moment | Rankings, "top" anything, percentages |
| Sign-in | Anyone | Cover, one email field | Sign-up, password, any hint of who's on the list |
| Not found | Anyone | One line | Any difference between "doesn't exist" and "not for you" |

## Voice
Plain, warm, short. Talk to the owner as "you" and about the owner by their byline. Say what will happen ("A new link stops the old one working"), never how the system works. No numbers about people: no views, no likes, no "3 people saw this".

## Accessibility checklist
- Every field has a label; help text sits inside the label so screen readers read it.
- Focus ring on every interactive element (`:focus-visible`).
- 44px targets, AA contrast in light and dark.
- No information by colour alone: "Only you" is a word *and* a dashed frame.
- Videos never autoplay; `playsinline` and `preload="metadata"` keep mobile data low.
