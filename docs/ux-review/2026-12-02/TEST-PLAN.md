# Sheaf UX test plan

Run against an isolated server (seeded test characters, your own characters untouched) with
Playwright driving Microsoft Edge. Every case takes a screenshot and records console errors.

**Fixtures:** `ux-fighter` (dwarf fighter, can level up, 7 weapons/items, coins, retainer, mule,
cart, notes), `ux-mage` (magic-user 3 with a spellbook), `ux-multi` (elf fighter/magic-user),
`ux-rac` (race-as-class dwarf), `ux-bare` (nothing carried, no company).

## Desktop (1440 × 900)

| ID | Case | Pass when |
|---|---|---|
| D01 | Roster | one small-sheaf card per character, New Character + Import slip |
| D02 | Roster card opens the sheet | clicking the card (not just the name) navigates to the sheet |
| D03 | Strike from the record | modal opens; a wrong name is refused; Esc closes; nothing deleted |
| D04 | Sheet fits the window | whole sheaf visible without page scroll; Sheet I content not clipped |
| D05 | Divider tabs | each tab lays its sheet on top; `aria-selected` follows; lower sheets inert |
| D06 | Keyboard stepping | → and ← step through sheets in order |
| D07 | Deep link | `#sheet-3` opens Possessions on load |
| D08 | Level-up seal | live seal opens the level-up modal |
| D09 | Ability breakdown | score opens its modal; Esc closes |
| D10 | HP popover | anchored under the HP box; Damage 1 lowers HP; Sheet I stays on top |
| D11 | Weapon row | opens the item modal |
| D12 | To-hit matrix | Attack/THAC0 opens the matrix |
| D13 | Saves and AC | save opens its modal; AC shield opens AC breakdown |
| D14 | Rules in play | Rules field opens the modal |
| D15 | Particulars | feature row opens the feature modal; notes open the notes modal |
| D16 | Shop drawer | opens; buying a dagger lowers the purse; drawer stays open |
| D17 | Purse coin | coin opens its convert/move modal |
| D18 | Encumbrance | bar opens the encumbrance modal |
| D19 | Retainer mini sheet | opens; HP + raises HP and the card stays open |
| D20 | Animal and vehicle mini sheets | open from their Company rows |
| D21 | Hire modal | opens with the hire form |
| D22 | Many weapons | Sheet I with 7 weapons/items: does the weapons table overflow the sheet? |
| D23 | Grimoire | caster gets sheet IV with the unmemorised dot; spell row opens its modal; Memorise opens the spells drawer |
| D24 | Multiclass | one XP line per class; Sheet I not clipped |
| D25 | Race-as-class | identity row shows the race once |
| D26 | Bare character | empty states read well ("none sworn" etc.), nothing broken |
| D27 | Print render | sheets I–III (IV for casters) on the desk; saves show numbers; no links |
| D28 | Wizard tabs | divider tabs; done steps link back; locked step shows a seal |
| D29 | Select one | highlighting a race fills the detail card; choosing it and Next reaches Class |
| D30 | Unavailable choice | unavailable classes struck through with a reason, radio disabled |
| D31 | Rules of the Table | ink checkboxes toggle; Save shows "Settings saved" |
| D32 | Console | no console errors on any page |
| D33 | Share popover | hosted-only — not testable locally |

## Phone (375 × 812, touch)

| ID | Case | Pass when |
|---|---|---|
| P01 | Sheet layout | no sideways scroll; sheet scrolls itself; rails hidden; ink rail shown |
| P02 | Bottom tabs | all tabs inside the screen, side by side, not overlapping |
| P03 | Tab tap | tapping a tab lays that sheet on top |
| P04 | Swipe | swiping left steps to the next sheet |
| P05 | List cap | a long list shows six rows + "… n more ☞"; it opens full-screen and closes |
| P06 | Modal on phone | a modal fills the screen and closes |
| P07 | Plaque menu | ☰ opens the menu |
| P08 | Roster on phone | single column, no sideways scroll |
| P09 | Wizard on phone | tapping a race row opens its entry with Select |
| P10 | Tablet (768 × 1024) | the phone layout applies, nothing clipped |
