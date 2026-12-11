# Audit of the prototype, and what changed

The prototype ("Private Stories") worked and was well tested. This repo keeps its behaviour and fixes what a product team would flag before calling it an MVP.

| Area | Found | Changed |
|---|---|---|
| Name | "Private Stories", recap called "Lifed" | App is **Lifed**; the recap is **Your year** (`/me/year/{y}`) |
| Code | One 875-line file | Split into app, config, models, media, songs, feeds |
| Design | Colours and spacing hard-coded inline; the coral was used for buttons, dates and chapters at once; a cursive font varied by device | Token-based stylesheet; one meaning per colour; two type voices (person / app); no inline styles |
| Security | CSP allowed `'unsafe-inline'` styles | `style-src 'self'`; a test fails if any page carries an inline style |
| Owner home | Composer always open above the story; settings mixed into cards | Composer folded behind "+ Add a moment"; four labelled panels; "Your people" in the bar |
| Moment tools | Share and Delete buttons under every moment | Folded under "Change this moment" so the story reads clean |
| Private moments | "just me" pill only | Dashed frame + "Only you" tag: shown by shape and word, not colour |
| Guest notes | Placeholder text told guests what to write | Removed; the field just says who will read it |
| Rules bar | "No search · no chat · no counts" banner on pages | Removed. The product shows it; it doesn't need to say it |
| Copy | "Secret link", "Lifed {y}" | "Private link", "Your year {y}" |
| Repo | No packaging, CI or container | pyproject, pinned requirements, Makefile, Dockerfile with ffmpeg, GitHub Actions running ruff and pytest |
| Env vars | `PP_*` | `LIFED_*`; cookie `lifed_session` |

## Known gaps
- Sign-in email isn't wired to a provider (prints to the console).
- RSS imports and the Spotify lookup are tested against stand-ins; the sandbox couldn't reach the real sites.
- The layout was checked by reading the rendered HTML and the contrast maths, not in a real browser on a phone.
- No backup or deploy yet; both wait for your yes.

## Design review, December 2026: v1 to v2
Every screen was rendered at 390px wide and looked at against photo-first apps (Instagram profile and post, VSCO, Glass, Apple Photos Memories). What was wrong with v1, and the principle from [design-principles.md](design-principles.md) behind each fix:

| v1 problem | v2 change | Principle |
|---|---|---|
| A sunflower cover filled about 40% of the first screen before any photo | Cover replaced by a three-line profile; the first photo is on screen one | 1. The photo is the interface |
| Photos sat in a white mat with padding and a print shadow | Media runs edge to edge, no mat, no shadow | 1. The photo is the interface |
| Composer and four settings panels lived on the home page | Moved to `/me/new` and `/me/settings`; home is only the story | 2. One clear order per screen |
| Coral italic dates, uppercase coral "CHAPTER 1", "Change this moment" under every moment | Dates and chapter numbers in 13px grey; owner tools behind "···" | 3. De-emphasise before you emphasise |
| Serif and sans, about eight sizes, bold, italic and uppercase | One sans, four sizes, two weights | 4. A small, fixed type scale |
| Yellow, coral, paper and red competed with the photos | Greyscale frame; yellow only as the wordmark dot | 5. Colour is the photos' job |
| Cards, boxes and dashed frames separated things | Space on a 4px grid separates moments; one hairline style | 6. Space groups, lines rarely |
| "Add a moment" as a grey pill mid-page; settings links buried | "+ New" and "Settings" top right, swipe for more photos with a 1/3 count | 7. Familiar patterns, thumb-sized targets |
| Your year repeated the yellow block and framed its strip | Opens on a full photo with the year over it; a three-across grid | 1 and 6 |
