# Sheaf UX — test report and critical review

2 Dec 2026, branch `sheaf-ux-glowup`. The cases are in [TEST-PLAN.md](TEST-PLAN.md). Playwright drove Microsoft Edge against an isolated server with five seeded characters:
- a fighter with company;
- a magic-user with a spellbook;
- a multiclass elf;
- a race-as-class dwarf;
- an empty thief.

Selected screenshots, compressed, are in [img/](img/): `review-*` was taken during the review (after the first round of fixes, before the follow-ups), `c5-*` is the frozen C5 reference, and `after-*` is after the follow-ups. To regenerate the full set, see [harness/README.md](harness/README.md).

## 1. Results

| | First pass | After fixes |
|---|---|---|
| Desktop D01–D32 | 28 pass · 3 fail · 1 harness-only | **32 pass** |
| Phone/tablet P01–P10 | 8 pass · 1 fail · 1 warn | **10 pass** |
| D33 share popover | skipped (hosted sign-in only) | skipped |

### Found and fixed (subagents, then re-verified here)
| # | Problem | Fix |
|---|---|---|
| 1 | **Hover looked broken.** A leftover rule from the old design, `button:hover{background:ink;color:white}`, outranked the sheet's buttons. Saves, HP, AC, level-up and gem buttons turned into black slabs. Ability scores, Rules and encumbrance turned white text on parchment, which is invisible. | Generic hovers wrapped in `:where()` and set to the reference's rubric tint with ink text. A second test scans every `:hover` rule for ink slabs or light text. A probe of 619 controls found none. |
| 2 | **Multiclass Sheet I overflowed by 53px.** Each class's XP line wrapped over 4–5 lines in a ~60px column. THAC0 and encumbrance ran under the border. | Each class is now one aligned grid row: name · value · pips · prime note · seal. The overflow is 0px, and also 0px with three classes. |
| 3 | **Ability detail cells overlapped.** This hit the INT row on desktop, and STR, INT, DEX and CHA on phone (up to 11 collisions). | Cells size to their content. Dense rows stack the label over the value. Overlaps are now 0 on desktop and phone. |
| 4 | **Phone divider tabs were staggered and up to 2px off-screen.** Credits were also drawn over them. | The stagger now comes from CSS, so on phone the pile is squared. Tabs share one baseline, 12px clear of the bottom edge with 6px gaps. Four tabs fit. |
| 5 | **Phone "… n more ☞" opened inside the sheet, not full screen.** | While open, the leaf's filter, transform and clip are dropped. The list fills 375×812 with its own scroll, and the close seal has a 44px touch target. |
| 6 | **`/favicon.ico` returned 404**, the only console error. | A wax-seal SVG favicon, linked in both shells and served at `/favicon.ico`. |

**Decision for you:** to match the reference, the credits footer is hidden on the phone **sheet** page only. That page therefore doesn't show the CC BY attribution for game-icons.net; every other page still does. The alternative is to show the credits below the tabs, at the cost of about 60px of page scroll.

### Still open (not fixed)
- ~~**Phone: single-class Experience wraps.**~~ Fixed afterwards: the track stacks on phone and the line reads on one row ([P-xp-ux-fighter](img/review-P-xp-ux-fighter.jpg)).
- **Phone: long names are cut off.** "Brannoc Ironh…" ends in an ellipsis. A record sheet should shrink the lettering to fit rather than cut it.
- **Text size floor** (spec §4.2: captions ≥10px rendered). At 1440×900 (scale 0.91) the small-caps labels in the ability cells render at **7.7px**, and 16 more Sheet I labels fall between 8 and 10px. This breaches an anti-goal, and the reference has the same problem.

## 2. Critical review against C5 and the design language

The brief (spec §1) asks for parchment record sheets on a candle-lit desk, evocative in the way of old-school rulebooks, the AD&D 2e CD-ROM builder and the BG2 journal. It must also stay **a working tool at the table**, without decoration that hurts legibility.

### What it gets right
- **The metaphor lands.** The desk, candle glow, torn sheets with deckled pile edges, painted banderoles, rubric initials and right-edge divider tabs read as C5 at a glance. The shuffle keeps the feel the owner called "amazing".
- **Sheet I matches the reference's structure almost exactly:** name cartouche, ruled identity fields, ability boxes, save roundels, AC shield, HP trapezoid, to-hit matrix and Movement.
- **It is one language end to end.** Roster cards are small sheaves, the wizard uses divider tabs, and settings and print sheets are on the same desk. That meets the "two looks side by side" anti-goal, apart from the hover bleed, now fixed.
- **Interaction parity holds.** Every action is still one touch from the thing it acts on (tests D08–D23).

### Where it falls short of C5, worst first

1. **Possessions is the furthest from the reference** (compare [D05-sheet3](img/review-D05-sheet3.jpg) with [ref 3](img/c5-desktop-3.jpg)).
   - C5 has a quiet ledger: game-icon glyphs per item, red `×7` quantities, "Worn & wielded" with a cn column, an italic "no armour" placeholder, and nested containers shown by indent.
   - The live sheet instead has:
     - no icons;
     - **Unarmed** listed as an equipped item;
     - **coins repeated as inventory rows** even though the Purse shows them;
     - a heavy dark band for every location, including the **empty** ones ("Stashed 0 items · Biscuit 0 items · Cart 0 items").
   - The C5 encumbrance bar marks the 400/600/800 thresholds and names the state ("— unencumbered"). The live bar does neither.
   - This is the sheet players use most, and it reads like a database view rather than a page in a book.
2. **Sheet I's right side is half empty.**
   - C5 fills the space beside the name with Player / Campaign / Rules / Begun. Locally, only Rules shows, which leaves a blank quadrant.
   - C5 puts an **Initiative** roundel beside the AC shield. Live drops it, so the Combat block is lopsided and initiative is hidden in a DEX cell.
   - C5's weapon table has a **Hit** bonus column and an "Attack / Missile" line. Live repeats THAC0 in every weapon row, which duplicates the THAC0 line below it.
3. **Particulars:**
   - A single note floats in the **middle** of the notes box ([D15-sheet2](img/review-D15-sheet2.jpg)). C5's note starts on the first rule and reads like handwriting on lines.
   - The Special Abilities list is noisy. It shows rules sub-headings as if they were abilities ("Ability Modifiers", "NPC-Only Classes (Referee Option)") and "Combat" twice, from both race and class.
   - The text is smaller than C5's, with the source pushed far right rather than inline.
4. **Grimoire:**
   - C5 gives each spell a hollow memorise circle and has a "Memorised today · 0 of 1 — the slate is clean, Memorise ☞" strip. Live has neither, so memorising is invisible until you open the drawer.
   - The header says "arcane caster" without the level.
5. **Navigation:** C5's plaque has **Characters · Campaigns · Settings** with an underline on the active link. Live shows only "Settings", so the way back to the roster is an unlabelled plaque.
6. **Repetition breaks the illusion.**
   - The cup-ring stain sits in the same place on every sheet, and on the reference too. It lands on data: the matrix's 15/16 columns and the Company list.
   - Real paper doesn't repeat. The ring should be seeded per sheet, or pushed into the margins.

### Against the inspiration and the legibility anti-goal
- **Uncial on controls hurts reading.** Uncial is right for titles and banners. On action labels, its letterforms mislead: **"Hire" reads as "Dire"**, and "Grant", "Rest", "Shop" and "Manage" all need a second look. C5 has the same problem. The 2e builder and the BG2 journal kept ornament for headings and used a plain serif for anything you click. Move button and gem labels to IM Fell SC or Alegreya Sans SC.
- **The micro-labels are under the floor.** See §1 (7.7px). The fix is to drop labels a dense row doesn't need, or let Sheet I's ability block take more height. The sheet has space now that the multiclass block is compact.
- **Contrast is good.** Body ink on paper is well above AA. Muted greys appear only in captions.
- **The phone keeps the metaphor** with bottom tabs, a deckled sheet and the scroll rail. It is now cleaner than the reference's own phone layout, whose tabs also hang off-screen. Long names and the Experience line are the two places it still feels squeezed.

### Follow-ups — done (second round, subagents, re-verified)
All six items below were built: see the CHANGELOG row and [img/](img/) (`after-*`) screenshots. Rulings: referee-option features hidden from the live sheet (kept in print); duplicate "Combat" kept with inline source; encumbrance state shows what the engine computes (treasure column / band + movement), ticks only in detailed mode; initiative ring reads "d6 · per side" when individual initiative is off (DEX initiative cell dropped then); no Player/Begun (spec §5.4) — meta block rebalanced instead; divider tabs keep Uncial, every clickable label and nav uses IM Fell SC (with Alegreya digits); lanterns/torches get no glyph (no data tag). Full suite 2495 passed; UX run 42/42 (+1 hosted skip).

### Suggested order (original)
1. Possessions: icons, hide empty locations, drop Unarmed and the coin rows, threshold ticks.
2. Labels: Uncial off controls, and bring the micro-labels up to the floor.
3. Sheet I: Initiative roundel, the Hit column, and something useful in the right quadrant.
4. Particulars: notes from the top, abilities filtered.
5. Grimoire: memorise circles and the memorised-today strip.
6. Navigation and stain: add a Characters link, and seed the ring per sheet.
