# Demonic Grimoire magic items: automation audit

Source: the supplied `demonic-grimoire_magic-items.md` rules excerpt. All **75** entries in its eight item tables are included: **48 MagicItems and 27 enchantments**. Existing cursed items justify including this excerpt's cursed entries. The `ose_demonic_grimoire:magic_items` switch controls discovery.

The import follows the existing catalog's automation level. Normal enchanted weapon/armour bonuses, class restrictions, hands, ammunition loading, source filtering and encumbrance use the existing engines. Descriptions retain complete special rules, limits and generation tables. Grimoires appear with miscellaneous magic items; only the three actual scrolls use the one-coin scroll weight. No book weight is inferred from this excerpt.

**Counters only account for uses.** Spending one does not cast, heal, roll a save, change alignment or apply a condition. Daily counters require a manual reset after the appropriate day/dawn/24-hour interval; Demon Hand requires a week. Rest does not reset magic-item counters. Finite cloak/talisman/rod/staff/wand pools must not be reset as if daily powers. The existing generic reset button is a GM override, not a recharge rule.

## Gaps worth closing next

1. **Activation and timed effects.** Separate worn from activated state; support temporary modifiers and senses. This would automate Berserker's +2 attack/damage, Bloody Eye's vision, Hell-Wolf's alternate stats, potion effects, and Gauntlets' damage/HP cost. Gauntlets currently use Equip to represent activation, giving THAC0 11 [+8] only when that improves the wearer.
2. **Damage interception and combat triggers.** Martyr needs a separate 9 hp pool with daily 1d8 recovery. Shardblast needs an expended shell state, AC penalty and six-hour recovery. On-hit/on-kill/natural-20 hooks would serve many weapons and both shields. Target choice and enemy effects remain referee decisions.
3. **Wielder eligibility and target-dependent attacks.** Unholy Reaver has a safe +1 headline plus visible conditional +2 attack/damage and +4 saves against magic for a Chaotic caster of clerical spells. Its +3 eligibility and double damage are manual. This is also an existing Holy Avenger gap. Heart-Seeking requires an automatic hit and fixed 1d6+4 damage, bypassing the ordinary bow profile; Infernal requires chained target attacks.
4. **Item spell actions and costs.** Existing charged rods/staves/wands have counters and descriptions, without attack profiles, caster-type enforcement or spell-casting buttons. Crown of Pain needs spell-specific self-damage (1d3/2d3/4d3/5d3). Staff of Demonic Power needs its final-charge destruction/summon consequence. Preserve this behavior until an item-activation engine can apply costs and effects together.
5. **Granted languages, senses and protections.** Torc of Demonic Speech should eventually contribute Demonic to the known-language list while worn. Eye of Arcane Sight/Bloody Eye need structured senses. Immunities, resistance percentages and environment protection need display and effect support, rather than pretending they are ordinary save bonuses.
6. **Resource types and permanent consequences.** Distinguish daily/weekly recharge from finite charges, candle burn time, necklace spheres by demon type, and soul occupancy. Per-item notes already have engine/routes but need a visible editor for manual tracking. Add curse locking/removal, permanent ability loss, grafting, lycanthropy, alignment changes and Soul Taker's earned hit dice only when these state changes can be represented accurately.

### Missing referenced content

- **Shackles of Agony** (p27), **Conflagration** and **Immolate** (p45) have no spell definitions under `data/spells/`. Their names/page references remain in Crown of Pain and Staff of Hellfire. The excerpt does not supply their full rules; obtain the spell excerpts before adding automation. Finger of Death already exists as a reversed cleric spell; it is not missing content.
- Summoned demons (including Imp, Soul Larva and Pit Fiend) and the Demons by Rank/name/sigil tables are not supplied as creature catalogs in this import. Summoning is descriptive; no companion stat blocks are invented.
- Demonology procedures, binding/bargaining, possession, and plane effects reference other book sections. The provided item-specific generation tables are preserved, but those broader systems require their own rules excerpts.

## Armour and shields — 8

All automate their listed AC modifier and half-weight enchanted-armour behavior. A usage counter is not armour hit points.

| Item | Additional automation | Still manual |
|---|---|---|
| Chainmail +1, Man-Trap | One-use daily counter | Target limits, paralysis saves, chains, duration/tether |
| Cursed Armour -1, Bleeding | Cursed metadata | Wound tracking, recurring damage, bandaging, curse consequences |
| Leather Armour +1, Hell-Wolf | One-use daily counter | Wolf stats/attack/movement, absorbed equipment, casting restriction, animal reactions |
| Leather Armour +2, Shardblast | — | Trigger, 3d6 area damage/save, -2 AC for six hours, regrowth |
| Plate Mail +2, Demon Skin (Cursed) | +2 vs fire in situational save notes; cursed metadata | Half fire/heat damage, fused-armour curse/removal |
| Plate Mail +2, Martyr | — | 9 armour hp, damage interception, dawn 1d8 recovery, destruction conditions |
| Shield +1, Chaos | — | Attacker save, visions, 1d4 duration and 2d6 behavior |
| Shield +2, Hungering | — | Attacker/weapon trapping, repeat saves, digestion, unarmed damage |

## Miscellaneous items — 18

Worn/grafted items can be equipped and retain their description; equipping alone does not activate a described spell or roll a peril save.

| Item | Automation | Still manual |
|---|---|---|
| Cloak of Flayed Skin | Rolled 2d10 finite uses | 1d6+1 healing, other targets, mutated limb restoration |
| Cloak of Shadows | One-use daily teleport counter | Shadow prerequisites, near-invisibility and teleport destination |
| Crown of Domination | Worn state | Charm, WIS-loss save, NPC threshold, curse/removal |
| Crown of Pain | Worn state | Spell choice/casting and matching self-damage |
| Cubic Gate | Full rules and plane table | Face-to-plane assignments, portals, transport and encounters |
| Curse Doll | Full rules | Sympathetic subject, pain penalties/save and remote curse spells |
| Demon Hand | Grafted/worn state; one-use weekly counter | Finger of Death, graft/removal and first-use alignment change |
| Demon Talisman, Demon Lord | Worn state; one finite service counter | Specified sigil, immunity, summons, service and shattering |
| Demon Talisman, Greater | Worn state; one finite service counter | As above; nine-hour service |
| Demon Talisman, Lesser | Worn state; one finite service counter | As above; nine-day service |
| Eye of Arcane Sight | Grafted/worn state | Graft/removal and detect invisible/magic within 60 feet |
| Fuliginous Candle | Full rules | Four-hour burn time, ritual link, banishment save and relight delay |
| Gauntlets of Unholy Strength | Equip represents activated state; THAC0 ceiling 11 | Double melee damage and losing 1 hp each round |
| Lyre of Sickness | Full rules | Melody, affected mortals, nausea save/duration and movement |
| Mask of the Were-Beast | +2 melee attack/damage while equipped | Animal appearance, donning save, lycanthropy and fusion |
| Necklace of Demons | Worn state; complete five-row sphere table | Type generation, typed sphere depletion and timed summoned servants |
| Torc of Demonic Speech | Worn state | Speaking/understanding Demonic in known-language display |
| Veil of Dissolution | Worn state; body-part table | Target disintegration, wearer save, loss escalation and consequences |

## Potions — 8

All use ordinary inventory acquisition and potion treasure weight. Like existing potions, their effects and consumption/dose choices are manual. Standard 1d6+6-turn secret duration is included wherever applicable; Crystal Stasis retains its explicit alternative durations.

| Item | Special behavior still manual |
|---|---|
| Demonic Ichor, Greater | Poison immunity, elemental half damage, mundane immunity, 50% magic resistance, mutation save |
| Demonic Ichor, Lesser | Poison immunity, elemental half damage, 25% magic resistance, mutation save |
| Potion of Beguilement | Lies, target save/HD limit, six-round belief, once per target per day |
| Potion of Crystal Stasis | Six sips vs full bottle, 2d6 turns/days, immobility, immunities, AC -1 [20], damage threshold and shatter save |
| Potion of Gelatinous Form | Dropped gear, movement/climbing/gaps, senses, no attacks, AC 5 [14], restricted damage types |
| Potion of Invisibility to Demons | Invisibility, greater demon detection save, optional six smaller doses |
| Potion of Rage | Five temporary hp, fear immunity, compulsory combat, +1 melee attack/+3 melee damage |
| Potion of Spider's Bite | Next-touch death save, melee attack, expiration risk to drinker |

## Rings — 8

All track worn state. None substitutes an unconditional numerical save bonus for immunity.

| Item | Additional automation | Still manual |
|---|---|---|
| Ring of Controlling Demons | — | Targets/save, concentration, once-per-turn limit, retaliation |
| Ring of Corrosion | One-use daily counter | Touch/volume, magic-item resistance and wielder save |
| Ring of the Hells | Complete plane table | Destination, removal return, sage study/control |
| Ring of Hell-Walking | — | Protection from the listed hell-plane environments |
| Ring of Shape-Stealing | — | Blood identity/expiry, transformation and acquired physical capabilities |
| Ring of Soul Trapping (Empty) | Separate acquisition entry | Death capture, occupancy, release, possession and resurrection |
| Ring of Soul Trapping (Occupied) | Separate acquisition entry | Soul identity, communication, possession resistance day and resurrection |
| Ring of Venom | One-use daily counter | Liquid volume, ingested poison and death timing |

## Rods, staves and wands — 8

Rolled finite charges: rods **1d10**, staves **3d10**, wands **2d10**. All support spend/reset through the item interface; reset is a GM override. The import repairs nonwearable charged-item controls and adds the missing manual reset control. Per-item notes have existing engine/routes but no visible editor. Each activation costs one charge and one round. Melee use and spells remain descriptive, matching existing items of these types.

| Item | Special behavior still manual |
|---|---|
| Rod of the Biting Blade | Dagger +1 melee, half-damage backlash, commanding enemy weapon/drop choice |
| Rod of Chains | Mace +1 melee, up to four chain attacks using wielder THAC0/1d8 damage |
| Staff of Demonic Power | Arcane restriction, staff +1 melee, striking, seven spells, final-charge pit fiend |
| Staff of Hellfire | Spell-caster restriction, on-hit burning and two-round damage, four spells |
| Staff of Rot | Divine restriction, staff +1 melee, disease save/penalties/healing restrictions/death |
| Wand of Fleshwarping | Arcane restriction, target save, attack/save/movement penalties, duration |
| Wand of Slime | Arcane restriction, cone/save, material-dependent armour destruction, flesh damage/fire removal |
| Wand of Torment | Arcane restriction, concentration, cumulative penalties, rooting save and bargaining |

## Scrolls and grimoires — 6

All have complete rules in item details. Grimoires are miscellaneous reference items; the protection/torment scrolls use normal scroll weight. None is represented as a memorisable spell source.

| Item | Special behavior still manual |
|---|---|
| Demonomicon | Week of study, contents generation, choosing demon names/sigils; full contents table retained |
| Grimoire of Demonology | Research eligibility, week of study, learned demonology procedures |
| Hellish Grimoire | Two weeks of study, plane knowledge, +2 peril save and 1d4-week recovery; full plane table retained |
| Scroll of Protection from Demons | Reading, HD-dependent demon counts, following circle, melee break, six-turn duration and consumption |
| Scroll of Torment, Greater | Personal sigil, spell-caster use, HD% backfire, concentration/penalties/rooting/bargaining |
| Scroll of Torment, Lesser | Type sigil for demons below 6 HD; otherwise the same ritual rules |

## Swords — 9

Normal attack/damage bonuses and sword-base proficiency/class/hand restrictions are automatic. Any sword base may be chosen except Imp-Blade, which requires a two-handed sword.

| Item | Additional automation | Still manual |
|---|---|---|
| Sword +1, Brimstone | One-use daily eruption counter | Sundering target/save, item destruction, eruption area/save/2d6 damage |
| Sword +1, Cinereal | — | Kill-triggered immolation and resurrection restriction |
| Sword +1, Emboldening | — | Target save, fixation/morale 12 and duration |
| Sword +1, Festering | — | Poison save, wounds, recurring damage, attack/AC penalty and magical healing |
| Sword +1, Gnashing | — | Armour degradation/destruction and maximum damage to unarmoured corporeal targets |
| Sword +2, Soul Taker (Cursed) | Cursed metadata | Trapped souls, slain-HD tally, up to three bonus class HD/hp, curse/removal |
| Sword +2, Torturer | — | Nonlethal 1 hp floor, following-round agony penalties |
| Sword +3, Unholy Reaver | +1 fallback; higher attack/damage and magic-save bonuses visibly conditional | Eligible +3 state, Lawful-target double damage and non-Chaotic contact damage |
| Two-Handed Sword +2, Imp-Blade | One-use daily counter | Eligible kill, imp service/duration and permanent loss of magic |

## Weapons — 10

Fixed weapon bases retain their normal damage, qualities, hands and class/proficiency restrictions. The arrows are available through Enchant, grant one arrow, show their special rules, and use the normal ammo count/load controls. Enchanted ammunition appears once, in the ammo UI.

| Item | Automation | Still manual |
|---|---|---|
| Arrow +1, Infernal | +1 adds to launcher attack/damage | Successive living targets within 80 feet, once per creature per round |
| Arrow of Heart-Seeking | Magical ammo, count/loading/details | Blood identity, seeking/automatic hit and fixed 1d6+4 damage |
| Battle Axe +2, Hell's Midwife | +2 attack/damage | Natural-20 double damage and timed Soul Larva servant |
| Chain +1, Infernal | +1 attack/damage; chain qualities | Entangled victim's automatic 1d6 fire damage and igniting objects |
| Dagger +1, Berserker | +1 attack/damage; one-use daily counter | Self-cut 1d4+1, +2 frenzy attack/damage and one-turn duration |
| Dagger +1, Bloody Eye | +1 attack/damage; one-use daily counter | Self-cut 1d4+1, held-only vision/detection until dawn |
| Dagger +1, Inquisitor | +1 attack/damage | Yes/no question, target save, truthful wound answer |
| Mace +1, Crushing | +1 attack/damage | Natural-20 armour/shield destruction and modified save |
| Spear +1, Demon Barb | +1 attack/damage; one-use 24-hour counter | Hit-triggered barbs, exclusions, death timer, cutting out/regrowth |
| Whip +1, Serpentine | +1 attack/damage; whip qualities | Entangled bite/poison/paralysis and weekly blood feeding/loss of magic |
