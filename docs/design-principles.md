# Lifed design principles

Seven rules every screen is checked against. Each one comes from a source and names what it changes in Lifed.

## 1. The photo is the interface
Content first, chrome last. Photos run edge to edge; nothing frames, mats or shadows them.
- Source: Apple HIG, Layout: "extend full-screen background content edge to edge"; differentiate controls from content. Instagram described its 2022 refresh as "content-forward".
- In Lifed: no cover block, no white mat or print shadow. Media fills the column width at 4:5, multi-photo moments swipe sideways.

## 2. One clear order per screen
Each screen has one thing that matters most, then the rest in falling order.
- Source: Apple HIG, Layout: "order content by relative importance". Refactoring UI: "Visual hierarchy is how important elements appear relative to one another."
- In Lifed: story home = photos > captions > dates. Settings and the composer leave the home page for their own screens.

## 3. De-emphasise before you emphasise
Make secondary things quieter rather than primary things louder.
- Source: Refactoring UI: "De-emphasizing secondary information is as important as emphasizing primary information."
- In Lifed: dates, "via Letterboxd" and help text are 13px grey. Edit tools sit behind a small "···". Nothing is uppercase, italic or coloured to stand out.

## 4. A small, fixed type scale
Few sizes, two weights, one family. Users judge hierarchy by size and weight long before colour.
- Source: NN/g, Visual hierarchy: use no more than three sizes for text roles; size and contrast are the main tools. Apple HIG, Typography: 17pt body on iOS, nothing under 11pt, avoid thin weights.
- In Lifed: 13 meta, 15 interface, 17 the person's words, 22 titles (the year number on Your year is the single exception). System sans (SF on iPhone), 400 and 600 only.

## 5. Colour is the photos' job
A greyscale frame so every photo looks right next to it. One accent, used once.
- Source: NN/g: save bright colour for the few things that need attention, red for danger, never colour alone. Refactoring UI: greys, a primary and an accent; "a system is a constrained set of options". Material 3 colour roles.
- In Lifed: ink, grey, hairline, field. Sunflower survives only as the dot in the wordmark. Red is text on destructive buttons only.

## 6. Space groups, lines rarely
Proximity says what belongs together; generous space between moments and chapters says where one ends.
- Source: Laws of UX, Law of Proximity and Common Region. Refactoring UI: "Always start with too much whitespace." Apple HIG: group related items with negative space.
- In Lifed: a 4px grid (4 to 64). 48px above a chapter, 32px between moments, 4 to 12px inside one. One hairline style, used for the bar, lists and the note quote.

## 7. Familiar patterns, thumb-sized targets
People already know how a photo app works; don't make them learn a new one. Make every control easy to hit.
- Source: Laws of UX, Jakob's Law (users prefer sites that work like the ones they know) and Fitts's Law; Hick's Law (fewer choices, faster decisions). Apple HIG: 44pt minimum tap target.
- In Lifed: a profile header, a feed, "+ New" top right, Settings beside it, swipe for more photos with a "1/3" count. Two actions in the owner's bar, one in a guest's. Every control is at least 44px tall.

## Checking a screen
1. Squint: is the photo the first thing you see?
2. Count text styles: four or fewer?
3. Remove any element whose job is decoration. Did anything get worse?
4. Is every tap target 44px or more?

## Sources
- Apple Human Interface Guidelines, Layout: https://developer.apple.com/design/human-interface-guidelines/layout
- Apple Human Interface Guidelines, Typography: https://developer.apple.com/design/human-interface-guidelines/typography
- Nielsen Norman Group, Visual Hierarchy in UX: https://www.nngroup.com/articles/visual-hierarchy-ux-definition/
- Laws of UX: https://lawsofux.com/
- Refactoring UI (Wathan and Schoger), notes: https://rjseymour66.github.io/webdev/refactoring-ui/
- Material Design 3, colour roles: https://m3.material.io/styles/color/roles
- Instagram brand refresh announcement (2022), about.instagram.com, described as "content-forward"
