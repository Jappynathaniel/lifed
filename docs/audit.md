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
