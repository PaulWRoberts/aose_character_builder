import json
import re
from pathlib import Path

from aose.models import CharacterSpec

DEFAULT_CHARACTERS_DIR = Path("characters")


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "character"


_CHARACTER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class InvalidCharacterId(ValueError):
    """Raised by safe_character_id for a value that isn't a valid character id."""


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


def unique_character_id(base: str, characters_dir: Path = DEFAULT_CHARACTERS_DIR) -> str:
    if not _character_path(base, characters_dir).exists():
        return base
    i = 2
    while _character_path(f"{base}-{i}", characters_dir).exists():
        i += 1
    return f"{base}-{i}"


def list_character_ids(characters_dir: Path = DEFAULT_CHARACTERS_DIR) -> list[str]:
    if not characters_dir.exists():
        return []
    return sorted(p.stem for p in characters_dir.glob("*.json"))


def load_character(
    character_id: str, characters_dir: Path = DEFAULT_CHARACTERS_DIR,
) -> CharacterSpec:
    path = _character_path(character_id, characters_dir)
    if not path.exists():
        raise FileNotFoundError(f"No character at {path}")
    with path.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    return CharacterSpec.model_validate(raw)


def save_character(
    character_id: str,
    spec: CharacterSpec,
    characters_dir: Path = DEFAULT_CHARACTERS_DIR,
) -> Path:
    path = _character_path(character_id, characters_dir)
    characters_dir.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(spec.model_dump(mode="json"), f, indent=2)
    return path


def delete_character(
    character_id: str, characters_dir: Path = DEFAULT_CHARACTERS_DIR
) -> None:
    path = _character_path(character_id, characters_dir)
    if path.exists():
        path.unlink()
