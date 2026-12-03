"""Seed an isolated state dir with characters that exercise every sheaf surface."""
import shutil, sys, uuid
from pathlib import Path

ROOT = Path(sys.argv[1]); STATE = Path(sys.argv[2])
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from aose.characters.storage import save_character, load_character
from aose.models import AnimalInstance, CoinStack
from aose.models.character import CharacterSpec, ClassEntry, ItemInstance
from aose.models.ruleset import RuleSet
from aose.web.app import create_app

if STATE.exists():
    shutil.rmtree(STATE)
chars = STATE / "characters"; chars.mkdir(parents=True)
(STATE / "examples").mkdir()
uid = lambda: uuid.uuid4().hex
AB = {"STR": 16, "INT": 15, "WIS": 12, "DEX": 13, "CON": 14, "CHA": 15}

def item(cid, equip=None, count=1):
    return ItemInstance(instance_id=uid(), catalog_id=cid, equip=equip, count=count)

# 1. A fighter who can level up, with a crowd of weapons, company and coin.
save_character("ux-fighter", CharacterSpec(
    name="Brannoc Ironhand", race_id="dwarf", abilities=AB, alignment="law",
    classes=[ClassEntry(class_id="fighter", level=1, hp_rolls=[8], xp=2500)],
    items=[item("battle_axe", "main_hand"), item("chain_mail", "armor"), item("dagger", count=3),
           item("short_bow"), item("hand_axe"), item("mace"), item("javelin", count=2),
           item("arrows", count=1)] if False else
          [item("battle_axe", "main_hand"), item("chain_mail", "armor"), item("dagger", count=3),
           item("short_bow"), item("hand_axe"), item("mace"), item("javelin", count=2)],
    coins=[CoinStack(denom="gp", count=480), CoinStack(denom="sp", count=37), CoinStack(denom="cp", count=12)],
    animals=[AnimalInstance(instance_id="mule1", catalog_id="mule", name="Biscuit")],
    other_possessions=["Bronze key", "Letter from the Baron"],
    notes="Owes the temple 50 gp. Hates goblins.",
    ruleset=RuleSet()), chars)

# 2. A magic-user with a spellbook (the Grimoire sheet).
save_character("ux-mage", CharacterSpec(
    name="Ysolde Vane", race_id="human", abilities={**AB, "INT": 17, "STR": 8}, alignment="neutral",
    classes=[ClassEntry(class_id="magic_user", level=3, hp_rolls=[4, 3, 2], xp=5000,
                        spellbook=["magic_user_magic_missile", "magic_user_sleep", "magic_user_light",
                                   "magic_user_detect_magic", "magic_user_charm_person"])],
    items=[item("dagger", "main_hand")], coins=[CoinStack(denom="gp", count=25)],
    ruleset=RuleSet()), chars)

# 3. A multiclass elf (fighter / magic-user).
save_character("ux-multi", CharacterSpec(
    name="Aerin Leafsong", race_id="elf", abilities=AB, alignment="neutral",
    classes=[ClassEntry(class_id="fighter", level=1, hp_rolls=[6], xp=300),
             ClassEntry(class_id="magic_user", level=1, hp_rolls=[3], xp=300,
                        spellbook=["magic_user_sleep"])],
    ruleset=RuleSet(multiclassing=True)), chars)

# 4. Race-as-class dwarf.
save_character("ux-rac", CharacterSpec(
    name="Durin Stonefist", race_id="dwarf", abilities=AB, alignment="law",
    classes=[ClassEntry(class_id="dwarf", level=2, hp_rolls=[8, 5], xp=2300)],
    ruleset=RuleSet(separate_race_class=False)), chars)

# 5. A bare character: nothing carried, no company.
save_character("ux-bare", CharacterSpec(
    name="Pell", race_id="human", abilities=AB, alignment="chaos",
    classes=[ClassEntry(class_id="thief", level=1, hp_rolls=[3])], ruleset=RuleSet()), chars)

# Hire a retainer through the real route.
app = create_app(characters_dir=chars, drafts_dir=STATE / "drafts", examples_dir=STATE / "examples",
                 settings_path=STATE / "settings.json")
c = TestClient(app, follow_redirects=False)
r = c.post("/character/ux-fighter/retainer/add", data={"name": "Sten", "class_id": "fighter",
           "level": "1", "race_id": "human", "alignment": "neutral"})
print("retainer", r.status_code)
r = c.post("/character/ux-fighter/equipment/buy", data={"item_id": "cart"})
print("cart", r.status_code)
print("seeded", sorted(p.stem for p in chars.glob("*.json")))
