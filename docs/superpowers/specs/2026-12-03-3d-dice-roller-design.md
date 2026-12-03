# 3D dice roller — design

**Date:** 2026-12-03 · **Branch:** `sheaf-ux-glowup` · **Size:** small feature

## Intent

Every time the app rolls dice, physical-looking 3D dice tumble across the screen
with sound, and whatever asked for the roll (ability scores, HP, gold, …) only
shows its result after the dice settle. Tabletop feel, not a UI flourish.

## Look

Opaque, matte, darker red dice (≈ `#7a1414`) with black numerals in the site's
old-style serif (IM Fell English), bevelled/rounded edges — reference: deep red
polyhedral set with black antique numerals. Transparent overlay; no felt/tray.
Sound: plastic dice on a wooden table (fits "parchment sheets on a desk").

## Approaches

1. **Server records dice, client plays them back predetermined** *(picked)*. The
   server stays authoritative (hosted campaigns are GM-governed — a client-side
   roll would be a cheat vector). Needs a library that can land dice on given
   values.
2. Client rolls physically and posts the values. Rejected: moves rule authority
   to the browser, breaks the "server owns every rule" invariant.
3. Hand-rolled three.js dice. Rejected: user asked to use a library.

Library: **`@3d-dice/dice-box-threejs`** (MIT, three.js + cannon-es). Supports
predetermined notation (`3d6@4,2,6`), d2–d20 + d100, chamfered geometry, custom
colorsets, `plastic` material, transparent canvas, and ships dice-hit/surface
MP3s.

## Design

- **Server.** `aose/engine/dice.py` gains a request-scoped *tray*
  (`contextvars`). Every physical die draw in the engine (`roll`, `roll_hp`
  — final kept value only, `roll_3d6_*`, blessed sets) records
  `{sides, value}` into the open tray. Weighted table picks (`random.choices`,
  `1dN` table rows where N isn't a real die) are not dice and are not recorded
  (only sides ∈ {2,3,4,6,8,10,12,20,100} are). `SpaRedirectMiddleware` opens a
  tray per app request and adds `"dice": [...]` to the `{"redirect"}` body when
  any were rolled. Non-SPA requests (tests, plain browsers) are unchanged.
- **Client.** `submit()` sees `dice` on the redirect, starts the roll and the GET
  of the redirect target in parallel, and commits the new page only after both
  finish. The library chunk loads lazily on first roll (never in SSR). A
  fixed, `pointer-events:none` canvas outside the transformed stage hosts the
  dice; dice linger briefly, then fade and clear.
- **Settings.** A small toggle in the page chrome cycles dice+sound / dice
  silent / off, remembered in `localStorage`. `prefers-reduced-motion` defaults
  to off. If the library fails to load, the roll is skipped silently and the
  page commits normally.
- **Assets.** The plastic dicehit + wood-table surface MP3s are copied into
  `aose/web/static/dice/sounds/` (committed, small).

## Follow-up: the player throws every extra die

Abilities roll one score per press. HP rolls one set per press: Blessed humans
throw a second set on a second press and keep the better total; under the
*re-roll 1s & 2s* rule a 1 or 2 stays on the page (struck once re-rolled) and the
player re-rolls just those dice until none is left. The secondary skill's d100 is
a real die; "roll for two skills" asks for two more presses, and a repeat or a
further roll-twice is struck and rolled again. Feature-choice tables stay one
press (weighted picks, not physical dice); level-up HP and retainers have no
re-roll rule.

## Left to the builder

Toss strength / scale tuning, linger timing, exact toggle placement and icon.
