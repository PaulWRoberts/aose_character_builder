# The Sheaf — site-wide UX glow-up

**Status:** design, awaiting approval · **Date:** 2026-12-02
**Visual reference (locked):** `docs/redesign/glowup/c5-scrolls.html` ("C5 · The Sheaf, scrolling").
The other files in `docs/redesign/glowup/` (A, B, C, C2–C4, `index.html`) are exploration and history only.
C5 sets the *look and interaction*. Where its placeholder content differs from this document, this document wins. Examples: its separate Treasure section, its Player/Begun fields, its delete-free footer, its Grimoire-only books list.

## 1. Intent

Give the whole app one evocative, physical look: **parchment record sheets lying on a candle-lit wooden desk**. The look draws on old-school rulebooks, the AD&D 2e Core Rules CD-ROM character builder, and the BG2 journal, but copies no TSR marks or art.

The character sheet should still be a **working tool at the table**. Every action stays on the sheet, next to the thing it acts on, as it does today.

The owner's words that set the direction:
- "lean into the old school rulebook … make it evocative";
- "real paper/parchment on a real table";
- "keep the layout to represent a sheet … multiple pages and a way to tab between them";
- "it should seem like we are … shuffling between multiple actual sheets";
- "everything should be sheaf".

### Goals
- One design language across every page: sheet, roster, wizard, settings, campaigns, login, print/share. Both the zine system and the legacy brown chrome are retired.
- On desktop, the character sheet is a **sheaf of fixed-size sheets**: you change sheets instead of scrolling the page.
- Higher contrast and appropriate, varied, open-licence typography and assets, all self-hosted.
- A first-class phone layout that keeps the same metaphor.

### Non-goals
- No changes to game rules, data shapes, routes or POST semantics. This is presentation only, except for moving delete (§6.6).
- The dice roller and roll history are not built here. Their desk space is accounted for (§4.6).
- No character portrait upload (§6.3).
- Tablets get no special treatment beyond the breakpoint in §8.

### Anti-goals (failure even if it technically works)
- Two looks living side by side once the work is done.
- An action that used to be one touch away on the sheet now needs a menu or a page change.
- Decoration that hurts legibility: numbers that can't be read at a glance, or text below the size floor.
- Scroll traps on touch (a scroll area inside a scrolling page).
- Visibly janky shuffling on an ordinary laptop.

## 2. Approaches considered

| | Approach | Trade-off | Verdict |
|---|---|---|---|
| **A** | **Replace in place, in stages.** Foundations first; the sheet next; companions; then every other page; then retire the old CSS. | A short transitional period where some page layouts are unconverted. Stage 1 restyles the global chrome so all pages share fonts, colours and the desk from the start. | **Chosen** by the owner |
| B | A theme toggle keeping the old sheet alongside | The sheaf and the scrolling sheet are structurally different, so this means two sheets maintained forever | Rejected |
| C | Everything at once on one long branch | Consistent on the day it lands, but the biggest change since the Svelte rewrite and nothing ships until all of it is done | Rejected |

## 3. Constraints carried forward (from `docs/STYLE-GUIDE.md` §6, still binding)

1. Closed overlays carry `pointer-events:none`. Only the open one receives clicks.
2. No `feTurbulence`, no `mix-blend-mode`. Texture comes from gradients and static images.
3. Self-hosted fonts must have their glyph coverage verified with fontTools (STYLE-GUIDE §8). This also covers the dingbats used: `☞ ❦ ✓ † ′ × ·`. If a face lacks a glyph, draw it as an inline SVG rather than relying on fallback.
4. Static files are served `no-cache`. Keep that.
5. Print degrades gracefully (§9).
6. Nothing reloads, so local picks re-derive from `app.dataVersion` or use `data-reset` (STYLE-GUIDE §6.7).
7. The overlay contract is unchanged:
   - one surface at a time;
   - opened via `data-modal` / `data-pop` / `data-drawer`;
   - dismissed by scrim, `[data-close]` or Esc;
   - state lives in `lib/overlay.svelte.js`.
8. Tests run with SSR (`AOSE_SSR=1`), so page HTML is real Svelte markup. Anything client-only must not change SSR output in a way that breaks route tests:
   - fit-to-window scale;
   - torn-edge geometry;
   - shuffle state.

## 4. The visual system

### 4.1 Tokens
These come from C5.

| Token | Value |
|---|---|
| `--ink` | `#1b1009` |
| `--ink-2` | `#3f2a18` |
| `--mute` | `#5e4428` |
| `--rule` | `#2a1a0e` |
| `--paper` | `#ecdcb2` |
| `--paper-hi` | `#f6ebcc` |
| `--paper-lo` | `#d6bd86` |
| `--stain` | stain colour, from C5 |
| `--burn` | burn colour, from C5 |
| `--rubric` (red accent) | `#a3160d` |
| `--rubric-dk` | `#6e0c06` |

- Body text is at least `--ink-2` on `--paper`. `--mute` is used only for secondary text and must stay at or above WCAG AA (≈5.5:1 on paper today).
- **No goldenrod variant.**

### 4.2 Typography (all SIL OFL, self-hosted Latin subsets)

| Role | Face | Use |
|---|---|---|
| `--unc` display | Uncial Antiqua | sheet titles, names, banner lettering, the sheets' divider-tab labels. **Not** button labels or nav links (owner review, 2026-12-02: on short click targets Uncial misleads — "Hire" reads "Dire", "Settings" reads "Sectings"; see `ux-report/REPORT.md` §2) |
| `--body` | IM Fell English (+ italic) | prose, item names, field values |
| `--sc` | IM Fell English SC | field keys ("Class:", "Experience:"); **every clickable label**: gem buttons (`.mini`, `.gbtn`), wizard/ledger buttons, footer prev/next, Level up, plaque and campaign nav, wizard step tabs. Its digits map to Alegreya (lining) |
| `--num` | Alegreya 500/700/800 | **every number**: lining, tabular figures (`.num`). IM Fell's old-style numerals are illegible ("11" reads as "II") |
| `--cap` | Alegreya Sans SC 700/800 | tiny uppercase captions under boxes and table headers |

The floor is 12px rendered for anything a player must read during play. Captions may go down to 10px rendered, but never below. See the scale clamp in §5.2.

### 4.3 Primitives (each a reusable Svelte component or CSS class)

- **Desk.** The page background:
  - Poly Haven `dark_wood` (CC0), self-hosted 1k JPEG;
  - a darkening gradient and a vignette;
  - a warm candle-glow gradient with a slow flicker (none under `prefers-reduced-motion`).
- **Plaque.** The top bar: a brass nameplate (app title, links to the roster) and Fell small-caps nav links: Characters · Campaigns (hosted only) · Settings, the current one underlined in rubric. On phones the nav collapses to the current section plus a ☰ menu.
- **Parchment** (`.parch`):
  - a layered gradient texture with stains, fibres and a faint cup ring seeded per sheet (position on a margin, size, echo angle; about one sheet in three has none);
  - inset burn shadows;
  - a **torn edge** as a seeded clip-path;
  - a drop shadow on a wrapper element, so the shadow follows the tear.
  The seed is derived from a stable id, so a given sheet always tears the same way.
- **Banderole** (section banner). A painted scroll banner, drawn as SVG via `border-image` 9-slice:
  - vermilion face with an iron-gall outline and brush streaks;
  - darker swallow-tailed ends with woodcut hatching;
  - a shadowed fold;
  - parchment-coloured Uncial lettering;
  - each one leans slightly differently (deterministic per banner).
  A tool row (Shop, Manage…) may sit beside it and wraps under it on narrow widths.
- **Gem button.** A small faceted red gem with a Fell small-caps label; it glows on hover. Used for every on-sheet action.
- **Wax seal.** A round red seal:
  - the overlay close button (×);
  - Level Up (live when `can_level`, greyed when not);
  - the "locked" marker in the wizard.
- **Ink fields.** A key in small caps, then the value on an inked underline. Boxed variants:
  - ability score boxes;
  - save circles;
  - AC shield;
  - HP trapezoid (number only);
  - initiative ring;
  - coin circles;
  - the to-hit matrix table.
- **Rails.** A vine-and-quatrefoil ornament (inline SVG tile) along the left, top and bottom of a sheet. Hidden on phones.
- **Ink scroll rail** (`ScrollArea`). For any fixed-size list area:
  - the native scrollbar is hidden;
  - in its place is a double ink rule with tick marks, barbed arrowheads at each end, and a lozenge knot (red centre) that rides the rule;
  - arrowheads scroll three lines, clicking the rule pages, and the knot can be dragged; wheel and touch scroll natively;
  - content fades at whichever edge has more beyond it;
  - the rail appears only when the content overflows;
  - group headings inside a list (Worn, Carried, Magic items…) are `position:sticky`, so you always know which group you're in.
- **Overlays.** One parchment card with a torn edge and a wax-seal ×:
  - **modal:** centred, with a scrim;
  - **wide modal:** the existing drawers (Manage equipment, Spells, Powers) become a wide sheet laid over the sheaf;
  - **popover:** anchored to its trigger, no scrim.
  On phones, modals and wide modals fill the screen as a leaf.
- **Toast / flash.** A small parchment slip near the bottom of the screen.

### 4.4 Assets (self-hosted, credited)

| Asset | Licence | Notes |
|---|---|---|
| Fonts above | OFL | Self-host; verify glyph coverage |
| game-icons.net SVGs | CC BY 3.0 | Self-host only the icons used. Rendered as CSS masks with `mask-mode:luminance` (the SVGs are white glyph on a black square), so they take `currentColor` |
| Poly Haven `dark_wood` | CC0 | 1k JPEG |
| Sketch placeholder: Howard Pyle, "Mounted Knight" (1903), from *The Story of King Arthur and His Knights*, Wikimedia Commons `File:Arthur-Pyle_Mounted_Knight.JPG` | Public domain | The only illustration in the sheet (§6.3) |

A **credits line** (fonts, icons, textures, illustration) appears in the site footer. CC BY requires it for the icons.

### 4.5 Motion
- **Shuffle:** described in §5.3.
- **Overlays:** a fade plus a slight scale, ~160ms.
- **Candle flicker:** described in §4.3.
- Everything respects `prefers-reduced-motion`: the shuffle becomes an instant swap and the flicker stops.

### 4.6 Space reserved for the dice roller
The sheet is centred on the desk for now. When roll history arrives, it takes the left of the desk and the sheet's fit-to-window scale (§5.2) shrinks to share the width. Nothing in this design may occupy that left area permanently.

## 5. The sheaf (character sheet, desktop ≥ 901px)

### 5.1 Sheets
- Each sheet is a fixed **1100 × 850** design-pixel page: US Letter, landscape.
- Content is laid out for that size and never scrolls the page.
- Spare space is filled with **blank ruled lines**, like a paper form.
- Every sheet has a footer: `☜ previous · ❦ Sheet II of IV ❦ · next ☞`.

### 5.2 Fit to window
- The stage (sheets plus tab margin, 1180 × 890) is scaled with a CSS transform by `k = min((W − 40) / 1180, (H − plaque − 34) / 890)`, clamped to `[0.8, 1.25]`.
- If the window is too small for `k = 0.8`, the page scrolls instead of shrinking further. (The C5 mockup clamps at 0.7, but the floor is raised to 0.8 for legibility.)
- Popovers anchor by `getBoundingClientRect` and work under the transform.

### 5.3 Tabs and the shuffle
- Each sheet carries **its own divider tab** on its right edge. Tabs are staggered vertically (I at the top, IV lowest), so every tab is visible whatever the order.
- The sheet on top has the brightest tab. Lower sheets are slightly shaded, offset and rotated (depth transforms from C5).
- **Choosing a tab pulls that sheet out of the sheaf to the right, by its tab** (~240ms), then lays it on top (~320ms). The others settle into their depth positions. This is the C5 animation; the owner called it "amazing", so keep its feel.
- Also:
  - ←/→ and PageUp/PageDown step through the sheets in order (not in pile order), unless focus is in a form field or an overlay is open;
  - the footer links do the same.
- Lower sheets are `inert` and hidden from assistive tech. Tabs are `role=tab`, the sheets `role=tabpanel`.
- Which sheet is on top survives every action, because nothing reloads. Opening the sheet URL starts on Sheet I. A `#sheet-n` fragment opens a specific sheet; this is my call (§12).

### 5.4 Sheet contents
These map the current `Sheet.svelte` sections. All existing triggers and overlays stay with their subject.

| Sheet | Shown | Contents (left → right, top → bottom) |
|---|---|---|
| **I · The Record** | always | **Identity:** name box; class, level, race, alignment; one compact XP line per class (`sheet.advancement`, up to three for demihuman multiclass; the layout reserves room for three) with Grant field, Drain link and wax-seal Level Up. **Meta block** on the right: Print · PDF and Share (gem buttons), Campaign (when assigned; ☞ opens the campaign, a second link opens "GM rules & grandfathered choices"), Rules ☞. There is no Player or Begun field: neither exists in the data. **Abilities** (score → breakdown modal; Temp. adj. cell → popover; prime-requisite tick). **Saving throws** (circles → breakdown; † conditional). **Combat:** Rest gem, AC shield, initiative ring, HP trapezoid (current / max, number only) → HP popover. **Weapons in hand** to-hit table (row → item modal; "full matrix ☞" → matrix modal), Missile. **Movement** (explore, encounter, overland; links to encumbrance) |
| **II · Particulars** | always | **Special abilities** (race + class features → feature modal), fixed area, takes the leftover height. **Innate · daily** (pips, Ready/Spent → innate modal). **Tongues & trade** (languages, literacy, secondary skills). Right column: **sketch frame** (§6.3) and **notes** (fixed area, edits via the notes modal) |
| **III · Possessions** | always | **Organised by location, as today** (`sheet.inventory_groups`; owner decision). **Equipment** (Shop, Manage) is one fixed area at full column height. It lists each location as a sticky group heading: Worn & wielded, Carried, each container (contents indented), Stashed, each animal and vehicle. Under each location are *everything* there: items, ammo (load state in weapon rows), coins, gems, jewellery, magic items, spell books and scrolls. Every row keeps its existing location-aware overlay (`modal-coin-{kind}-{id}-{denom}`, `loc_kind`/`loc_id`, …). **Purse** (right column): five coin circles for the **Carried** coins only, the ones the shop spends, each opening the existing Carried-coin overlay; Wealth ☞ gives the total across all locations. **Encumbrance** bar with threshold marks (→ encumbrance modal). **Company** (Hire): retainers, animals, vehicles; each row opens its mini sheet (§6.5). Fixed area, leftover height. No separate "Treasure", "Gems" or "Magic items" section, and no regrouping by kind |
| **IV · Grimoire** | when the character has spell lists or mental powers | **Spells** (Memorise, Manage): slot grid, memorised today, known by level. **Mental powers** (Manage), when present. **Books & scrolls** (Scribe): a cross-reference listing the **carried** spell sources, the ones that can be cast, read or copied. Each row opens the same source modal as its row on Possessions. Off-person sources appear only on Possessions; a non-caster's scrolls live only on Possessions. Layout: spells take the left column. With powers and no spells, powers take the left column. With both, powers take a fixed 6-row area at the top right and books & scrolls take the leftover. The tab shows a red dot when a slot is unfilled |

A non-caster has three sheets; the footer count ("of III") and tab stagger follow.

**Placement of the remaining current-sheet elements** (from the builder check):

| Element | Where |
|---|---|
| HP | The number in the trapezoid only (current / max), with no wound pips and no bar (owner decision) |
| Dead (`is_dead`) | A red rubber-stamp "☠ Dead" laid across the Combat block of Sheet I |
| Over-encumbered | Shown in red in Sheet I's Movement block and on the encumbrance bar |
| Situational saves | Listed under the save circles as † lines. The full text is in the save breakdown modal |
| Weapon proficiencies + non-proficiency penalty | Sheet II, in the "Tongues & trade" section, renamed **"Tongues, trade & arms"**. Weapon rows on Sheet I mark non-proficient weapons with the penalty |
| `LevelupChoices` (unspent proficiency/talent slots) | Opened from the live Level-up seal (§6.2). While unspent slots remain after levelling, the seal shows a red count and opens the pickers. They are never inline forms on a fixed sheet |
| Encumbrance-mode / optional-rules footer line | Folded into the Rules ☞ modal |
| Download PDF | Beside Print in the meta block ("Print · PDF") |
| Share URL, Copy, Stop sharing | The Share popover (as in C5) |
| GM rules & grandfathered choices | Link in the meta block's Campaign field |

**The rule for fixed areas:**
- Every list whose length depends on play gets a fixed area with the ink scroll rail.
- No list ever pushes other content off the sheet.
- Bounded content (abilities, saves, combat, coins) is never inside a scroll area.

## 6. Cross-cutting behaviours

### 6.1 Actions
Every existing route, form and overlay stays. Only its markup and styling change. Action buttons are gem buttons. The live sheet's overlay ids (`modal-*`, `pop-*`, `drawer-*`) and payload attachments keep working.

### 6.2 Level up
The wax seal next to each class's XP line is grey and inert until `can_level`. Then it becomes live, Uncial-labelled "Level up → n", and opens the existing level-up modal and choices.

### 6.3 Sketch frame
There is no way to set a portrait yet, so the frame shows **one fixed placeholder**: Howard Pyle's public-domain pen-and-ink "Mounted Knight" (1903; §4.4), self-hosted, lightly sepia-toned and captioned "Character sketch". It is the same for every character (owner decision). Portrait upload is a future feature; the frame is its slot.

### 6.4 Notes
The notes area is a ruled box. Tapping it opens the existing notes modal.

### 6.5 Companion mini sheets
- Retainers, animals and vehicles each get a **mini sheet**: a smaller torn parchment card (about index-card size).
- It is laid over the sheaf from the Company row with the same pull-out-and-lay-down motion, as a modal surface (scrim, ×, Esc).
- **Retainer:**
  - name, class/level, role, loyalty;
  - HP with wound/heal;
  - the controls that exist today: loyalty, role, promote a normal human, remove.
- **Animal / vehicle:** name, kind, load against capacity, what it carries, and its existing controls.
- The mini sheet shows what the companions payload provides today. If AC, saves or attacks for a retainer aren't in the payload yet, adding them is a separate, optional follow-up.
- On phones the mini sheet is a full-screen leaf.

### 6.6 Delete
- **Removed from the sheet.** It moves to the roster (§7.1), behind a confirmation ("Strike from the record … this cannot be undone").
- Same route: `POST /character/{id}/delete`.

### 6.7 Read-only renders
Share links, the campaign read-only view and print all use `sheet_print.html`, a no-form, no-link render. That property must hold.

**It stays a server-side Jinja render.** Production has no Node, and Svelte server rendering runs only in tests. This is the same split as today.
- It is restyled in the sheaf language and grouped into the same sheets (I–IV).
- It does **not** need to match the live sheet pixel for pixel: no fixed areas, no scroll rails, lists in full.
- On screen it shows all sheets one below another on the desk, with no tabs and no JS.
- In campaign view (`campaign_view=True`), the content of `campaigns/_sheet_gameplay.html` (storage-node inventory, documents, magic items with per-instance charges and modifiers) is added as a final **"Campaign Ledger"** sheet.

The live sheet and this render share the CSS (tokens, primitives) but not the markup. That duplication already exists today and isn't increased.

## 7. Every other page joins the sheaf

Stage 1 restyles the global chrome for every page at once: desk, plaque, typography, gems, fields, overlays. Each page then gets its layout in a later stage.

### 7.1 Roster (`Index.svelte`)
- Each character is a **small sheaf on the desk**: a top-sheet card with name, class/level (and race when separate), plus a campaign seal or "shared" mark when applicable.
- Clicking the card opens the sheet.
- Card actions, as gem links: Export, Share with players (campaign characters), Strike from the record (delete, confirmed).
- "New character" and Import are a parchment slip at the head of the roster.

### 7.2 Wizard (`Wizard.svelte` + `wizard/*`)
- The new character is **a record being written**. Each step is a sheet.
- The breadcrumb becomes divider tabs:
  - completed steps can be pulled back (back-navigation);
  - upcoming steps are blank tabs;
  - steps locked by a roll carry a wax seal.
- Choice grids (race, class) become a **"Select one" menu**, a parchment list with gem markers, with a detail card for the highlighted option (after the 2e CD builder).
- The step order and gating in `_wizard_steps` are unchanged.
- The wizard's equipment step keeps using `EquipmentUI` (Carried + Shop only, STYLE-GUIDE §7).

### 7.3 Settings
- A single sheet, "Rules of the Table", using the shared `RulesetFields` with ink checkboxes.
- The wizard's rules step uses the same component and look.

### 7.4 Campaigns (all `campaigns/*` pages)
- Rosters, activity, awards and receipts become **ledger sheets**: ruled tables, Uncial headings, banderole section banners, gem actions.
- Danger actions (withdraw, leave, reverse) use the confirmation pattern.
- The campaign character view embeds the read-only render (§6.7).

### 7.5 Login (`auth/login.html`)
- A single parchment card on the desk.
- The Google sign-in control keeps Google's own brand-compliant button.

### 7.6 Not found / errors
A parchment card with a short in-fiction line and a link back to the roster.

## 8. Phones and narrow windows (≤ 900px)

The ≤ 900px layout applies to phones and portrait tablets alike.

- **One leaf per screen.** The sheet fills the viewport below the plaque. Its sections stack in one column and **the leaf scrolls inside itself**, with the ink scroll rail along its right edge. No scale transform.
- **Tabs move to the bottom edge**, side by side (roman numeral over the name), within thumb reach. Tapping one pulls that sheet *down* out of the pile and lays it on top.
- **Swipe left/right** steps to the next or previous sheet. The incoming sheet is pulled in from the side swiped toward.
- **Each sheet keeps its own scroll position** across shuffles.
- **Inside a phone leaf, lists don't scroll on their own** (no nested scroll on touch). To stop one list burying the sections after it:
  - **a list longer than 6 rows shows its first 6** plus a "… n more ☞" row;
  - that row opens the whole list as a full-screen leaf overlay, which has its own ink rail.
  This is my call (§12). The alternative is splitting sheets into more phone tabs.
- **Order and compaction on The Record:**
  - identity → abilities → saves → combat → weapons → movement → meta block (player, campaign, rules, print/share) → footer;
  - the to-hit table drops its AC columns ("full matrix ☞" keeps the full table one touch away);
  - plaque nav collapses to ☰;
  - rails are hidden.
- **Overlays** are full-screen leaves on phones. Popovers become bottom-anchored slips.

## 9. Print

- `sheet_print.html` (and its CSS) prints **one sheet per landscape Letter page**, using the same sheet layouts.
- Ink only on a plain light background:
  - no desk, burn, stains or torn edge;
  - banners print as outlined banderoles;
  - fixed areas expand (no clipping).
  Each list prints in full, continuing onto a "continued" page when needed.
- The no-form/no-link property is unchanged.

## 10. Code shape (what the builder starts from)

| Area | Today | After |
|---|---|---|
| `aose/web/static/sheet.css` (zine + `LEGACY / SITE-WIDE` block), `campaigns.css`, `wizard_cards.css`, `print.css` | Two design languages | One stylesheet set for the sheaf (e.g. `sheaf.css` tokens/primitives + page files). The zine and legacy blocks are deleted |
| `frontend/src/pages/Sheet.svelte` (single scrolling layout) | Sections in columns | A `Sheaf` / `Leaf` / `Tab` component set; Sheet.svelte composes sheets I–IV from existing section components |
| `pages/sheet/*` modals, drawers, `InvPane`, `Companions`, `EquipmentUI` | Zine-styled | Kept; restyled. Companions rows open mini sheets |
| `components/Overlay.svelte`, `lib/overlay.svelte.js` | Overlay contract | Unchanged contract; new skin; phone full-screen variant |
| `aose/web/static/fonts/` (Oswald, Bitter) | Zine fonts | Replaced by the faces in §4.2 (verified). Oswald and Bitter are removed |
| Jinja: `base.html`, `sheet_print.html`, `auth/login.html`, `campaigns/_sheet_gameplay.html` | Mixed | Sheaf look; print rules per §9 |
| `docs/STYLE-GUIDE.md` | Documents zine + legacy | Rewritten for the sheaf. The canonical reference becomes `docs/redesign/glowup/c5-scrolls.html` (frozen) |

## 11. Stages (approach A)

Each stage lands working on `main`, with the test suite green and the docs updated per AGENTS.md: a CHANGELOG row and the ARCHITECTURE "Sheet & UI" section.

1. **Foundations:**
   - tokens, self-hosted fonts and assets (verified), primitives (§4.3) and overlay skin;
   - global chrome (desk, plaque, typography, buttons, fields) applied to **all** pages;
   - credits footer.
2. **The sheaf, desktop:** sheets I–IV, tabs, shuffle, fit-to-window, fixed areas with ink rails, delete moved to the roster.
3. **The sheaf, phones:** leaves, bottom tabs, swipe, list cap, full-screen overlays.
4. **Companion mini sheets.**
5. **Roster, wizard, settings, login, not-found.**
6. **Campaign pages, read-only render, print.**
7. **Retire the old design:**
   - delete zine/legacy CSS and old fonts;
   - rewrite STYLE-GUIDE;
   - freeze C5 as the reference;
   - update the `project-sheet-redesign` memory note.

## 12. Calls made by Claude (owner to check)

Owner decisions are recorded in the body: approach A, one design language, location-first Possessions, delete on the roster, companion mini sheets, the ≤900px breakpoint, and phone meta block last. The following are Claude's calls.

- A `#sheet-n` URL fragment opens a given sheet. A plain sheet URL starts on Sheet I.
- The desktop scale floor is 0.8, not the mockup's 0.7. Below that the page scrolls.
- On phones, long lists cap at 6 rows plus a "… n more ☞" row that opens a full-screen list, rather than splitting into extra tabs.
- Read-only share/campaign renders show all sheets one below another (no tabs or JS), preserving the no-form/no-link property.
- Print is ink-on-light: one sheet per landscape page, with lists continuing onto extra pages.
- Grimoire layout when a character has both spells and mental powers (§5.4).
- The roster shows characters as small sheafs (cards), not a ledger list.
- Player and Begun are dropped from the meta block, since the data has neither.
- Placement of the remaining current-sheet elements (table in §5.4), including level-up pickers opening from the Level-up seal.
- Read-only and print renders stay Jinja (no Node in production), restyled and grouped by sheet but not pixel-matched. Campaign game state becomes a final "Campaign Ledger" sheet.
- Sheet II special abilities: a feature with the data flag `mechanical.referee_option` (the races' "NPC-Only Classes (Referee Option)") is a creation-time eligibility rule, not something the character can do, so the live sheet's face leaves it out (`SheetFeature.referee_option`); the print sheet still lists it. Every other feature stays, with its source inline in small caps ("Combat · dwarf", "Combat · fighter"), so same-named race and class entries read apart and each keeps its own modal. A trailing "(Optional Rule)" moves from the name into the source ("Magic-Users and Staves · magic-user · optional rule"); the modal keeps the full title.
- Sheet IV: every book spell leads with C5's circle — hollow (in the book; a button that memorises it through the drawer's own `POST /spells/assign`, or opens the drawer when its circle has no free slot), filled (memorised, ready), struck (memorised, spent). A "Memorised today · n of m" line heads each caster block: "the slate is clean — Memorise ☞" when empty, the memorised names for an arcane caster (whose circles list the whole book), nothing more for a divine caster (whose circles list only what is memorised). The header names each caster type's level ("arcane caster · level 3"; a multiclass shows the casting class's level).

## 13. Left to the builder

- **Torn-edge implementation:**
  - per-element seeded clip-path (as in C5); or
  - a pre-rendered mask (e.g. `-webkit-mask-box-image` 9-slice).
  Choose whichever meets the motion budget: the shuffle runs smoothly (no visible jank) on a mid-range laptop. Use `will-change: transform` only during the animation.
- How fixed-area heights are expressed (flex/grid), as long as §5.4's allocation holds.
- Component boundaries and file names within `frontend/src/`.
- How the SSR test harness copes with client-only scale and tear (e.g. render the sheet unscaled server-side).
