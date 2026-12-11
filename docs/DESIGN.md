# Playful profile design

A personal collection of code, anime and reading. Aqua and Miku green lead; sky, lavender, peach, pink and lime provide a cohesive pastel palette across light and dark modes.

- **Responsive dual-device layout (mobile 360/390 px + desktop 1280 px+)**:
  - Wide cards (`Projects`, `Community`, `GitHub`) render at `392 px` with automatic height: two clean columns (`790 px`) on desktop, and full-width single column without letterboxing on mobile.
  - Contact pill badges (`166 × 30` + `90 × 30` = `260 px` with gap) fit on a single row inside GitHub's `263 px` inner width on 360 px mobile screens as well as desktop.
  - Section headers (`280 × 40`) render at native scale on desktop and scale cleanly on mobile.
  - Anime & Bookshelf tiles (`128 × 148`, 4 per section) form a 4-across row on desktop and a crisp 2 × 2 grid on mobile.
  - Character tiles (`84 × 132`, 9 items) form an exact 3 × 3 grid on 360/390 px mobile AND a single full-width 9-card row on desktop while keeping portraits uncropped (`xMidYMid meet`).
- **Visual hierarchy**:
  - The `800 × 210` hero pairs a multi-stop aqua-mint-blush backdrop, translucent water bubbles, stack pills (`Swift`, `Kotlin`, `Vue`, `Python`) and the original Miku/Tamako illustration with comfortable vertical margin.
  - Alternating Chinese/English typewriter SVG uses native discrete SMIL animation with a blinking cursor.
  - GitHub `stats` and `languages` twin cards are normalized to identical height so their bottom edges align flush.
  - Collectible interest tiles use subtle vertical pastel gradients, soft tinted borders and clean cover drop shadows.
- **Keep the profile terse**: no duplicate text navigation, source-method explanations or update-date boilerplate on the main page. Details belong in `docs/MAINTENANCE.md`.
