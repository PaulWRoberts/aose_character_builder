import json
import re
import uuid
from pathlib import Path

from aose.models import CharacterSpec, RuleSet
from aose.characters.database import HostedCharacters

DEFAULT_CHARACTERS_DIR = Path("characters")
CharacterStorage = Path | HostedCharacters


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "character"


_CHARACTER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class InvalidCharacterId(ValueError):
    """Raised by safe_character_id for a value that isn't a valid character id."""


class CharacterRulesConflict(ValueError):
    """An owner attempted to replace a campaign's effective character policy."""


def safe_character_id(character_id: str) -> str:
    """Return ``character_id`` if it is a path-safe token, else raise ``InvalidCharacterId``.

    Ids are normally slugs from :func:`slugify`, but they also arrive from URL
    path params and from the share registry — both untrusted. Validating here,
    at the one place paths are built, means no call site can forget.

    ``InvalidCharacterId`` subclasses ``ValueError`` — the pydantic
    ``ValidationError`` raised by a corrupted or stale character file is also
    a ``ValueError`` in v2, so route handlers must catch this narrower type
    rather than bare ``ValueError`` to avoid misreporting a broken file as
    "not found".

    Lives here rather than beside ``safe_uid`` in ``aose/web/auth/identity.py``
    because ``aose/characters/`` must not import from ``aose/web/``, and
    character ids exist with auth off too.
    """
    if not _CHARACTER_ID_RE.match(character_id or ""):
        raise InvalidCharacterId(f"unsafe character id: {character_id!r}")
    return character_id


def _character_path(character_id: str, characters_dir: Path) -> Path:
    return characters_dir / f"{safe_character_id(character_id)}.json"


def unique_character_id(base: str, characters_dir: CharacterStorage = DEFAULT_CHARACTERS_DIR) -> str:
    if isinstance(characters_dir, HostedCharacters):
        safe_character_id(base)
        existing = set(list_character_ids(characters_dir))
        if base not in existing:
            return base
        i = 2
        while f"{base}-{i}" in existing:
            i += 1
        return f"{base}-{i}"
    if not _character_path(base, characters_dir).exists():
        return base
    i = 2
    while _character_path(f"{base}-{i}", characters_dir).exists():
        i += 1
    return f"{base}-{i}"


def list_character_ids(characters_dir: CharacterStorage = DEFAULT_CHARACTERS_DIR) -> list[str]:
    if isinstance(characters_dir, HostedCharacters):
        with characters_dir.database.connect() as conn:
            return [row[0] for row in conn.execute(
                "SELECT slug FROM characters WHERE owner_uid = ? ORDER BY slug", (characters_dir.uid,))]
    if not characters_dir.exists():
        return []
    return sorted(p.stem for p in characters_dir.glob("*.json"))


def load_character(
    character_id: str, characters_dir: CharacterStorage = DEFAULT_CHARACTERS_DIR,
    *, identity: str | None = None,
) -> CharacterSpec:
    if isinstance(characters_dir, HostedCharacters):
        row = characters_dir.row(safe_character_id(character_id), identity=identity)
        spec = CharacterSpec.model_validate_json(row["spec"])
        characters_dir.loaded_revisions[character_id] = row["revision"]
        characters_dir.loaded_identities[character_id] = row["id"]
        return spec
    path = _character_path(character_id, characters_dir)
    if not path.exists():
        raise FileNotFoundError(f"No character at {path}")
    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return CharacterSpec.model_validate(raw)


def save_character(
    character_id: str,
    spec: CharacterSpec,
    characters_dir: CharacterStorage = DEFAULT_CHARACTERS_DIR,
) -> Path | str:
    if isinstance(characters_dir, HostedCharacters):
        safe_character_id(character_id)
        with characters_dir.database.transaction() as conn:
            has_campaigns = conn.execute("""SELECT 1 FROM sqlite_master
                WHERE type = 'table' AND name = 'assignments'""").fetchone()
            if has_campaigns:
                assigned = conn.execute("""SELECT c.spec, p.ruleset AS campaign_rules, a.grandfathered_items FROM characters c
                    JOIN assignments a ON a.character_id = c.id
                    JOIN campaigns p ON p.id = a.campaign_id
                    WHERE c.owner_uid = ? AND c.slug = ?""",
                    (characters_dir.uid, character_id)).fetchone()
                if assigned:
                    before = CharacterSpec.model_validate_json(assigned["spec"])
                    if before.ruleset != spec.ruleset:
                        raise CharacterRulesConflict("Campaign rules and content are controlled by the GM.")
                    from aose.campaigns.content import (
                        CampaignContentError, campaign_acquisitions_changed, validate_campaign_acquisitions,
                    )
                    if characters_dir.game_data is None:
                        if campaign_acquisitions_changed(before, spec):
                            raise CampaignContentError("Game data is required to validate campaign acquisitions.")
                    else:
                        validate_campaign_acquisitions(
                            before, spec, before.ruleset, characters_dir.game_data,
                            canonical_rules=RuleSet.model_validate_json(assigned["campaign_rules"]),
                            grandfathered_items=json.loads(assigned["grandfathered_items"]))
            conn.execute("""INSERT INTO characters(id, owner_uid, slug, spec, revision)
                VALUES (?, ?, ?, ?, 1) ON CONFLICT(owner_uid, slug) DO UPDATE
                SET spec = excluded.spec, revision = characters.revision + 1""",
                (uuid.uuid4().hex, characters_dir.uid, character_id, spec.model_dump_json()))
            row = characters_dir.row(character_id)
            characters_dir.loaded_revisions[character_id] = row["revision"]
            characters_dir.loaded_identities[character_id] = row["id"]
            return row["id"]
    path = _character_path(character_id, characters_dir)
    characters_dir.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(spec.model_dump(mode="json"), f, indent=2)
    return path


def delete_character(
    character_id: str, characters_dir: CharacterStorage = DEFAULT_CHARACTERS_DIR
) -> None:
    if isinstance(characters_dir, HostedCharacters):
        safe_character_id(character_id)
        with characters_dir.database.transaction() as conn:
            conn.execute("DELETE FROM characters WHERE owner_uid = ? AND slug = ?",
                         (characters_dir.uid, character_id))
        return
    path = _character_path(character_id, characters_dir)
    if path.exists():
        path.unlink()
