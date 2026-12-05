import random
import re
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Generator, Optional

_DICE_RE = re.compile(r"^\s*(\d+)d(\d+)\s*([+-]\s*\d+)?\s*$")
_NDS_RE = re.compile(r"^\s*(\d+)d(\d+)")

# -- the dice tray -----------------------------------------------------------
# While a tray is open (one per app request, see ``SpaRedirectMiddleware``),
# every real die the engine rolls is recorded as ``{"sides", "value"}`` so the
# front end can replay it as 3D dice landing on the same faces. Table picks with
# an odd number of rows (``1d7``) are not physical dice and are not recorded.
PHYSICAL_SIDES = frozenset({2, 3, 4, 6, 8, 10, 12, 20, 100})
_TRAY: ContextVar[Optional[list[dict]]] = ContextVar("dice_tray", default=None)


@contextmanager
def tray() -> Generator[list[dict], None, None]:
    """Record every physical die rolled inside the block into the yielded list."""
    rolled: list[dict] = []
    token = _TRAY.set(rolled)
    try:
        yield rolled
    finally:
        _TRAY.reset(token)


@contextmanager
def unrecorded() -> Generator[None, None, None]:
    """Roll inside the block without putting dice in the open tray: background
    generation (a hired retainer's hit dice, kit and spells) the player gets no
    readout for, so 3D dice landing would only puzzle them."""
    token = _TRAY.set(None)
    try:
        yield
    finally:
        _TRAY.reset(token)


def record(sides: int, value: int) -> None:
    """Put one rolled die in the open tray (no-op without one)."""
    rolled = _TRAY.get()
    if rolled is not None and sides in PHYSICAL_SIDES:
        rolled.append({"sides": sides, "value": value})


def _die(r: random.Random, sides: int) -> int:
    value = r.randint(1, sides)
    record(sides, value)
    return value


def roll(dice: str, rng: Optional[random.Random] = None) -> int:
    """Roll standard NdS or NdS+M notation."""
    m = _DICE_RE.match(dice)
    if not m:
        raise ValueError(f"Invalid dice notation: {dice!r}")
    n, s = int(m.group(1)), int(m.group(2))
    mod = int(m.group(3).replace(" ", "")) if m.group(3) else 0
    r = rng or random.Random()
    return sum(_die(r, s) for _ in range(n)) + mod


def roll_3d6_in_order(rng: Optional[random.Random] = None) -> list[int]:
    r = rng or random.Random()
    return [sum(_die(r, 6) for _ in range(3)) for _ in range(6)]


def roll_3d6_in_order_detailed(
    rng: Optional[random.Random] = None,
) -> list[list[int]]:
    """Like :func:`roll_3d6_in_order` but keeps the individual dice.

    Returns six lists of three d6 results (the score is their sum). Used by the
    wizard to show what each die rolled; this detail is draft-only and never
    persisted to the character."""
    r = rng or random.Random()
    return [[_die(r, 6) for _ in range(3)] for _ in range(6)]


def roll_3d6_detailed(rng: Optional[random.Random] = None) -> list[int]:
    """One ability score's three d6, kept individually (the score is the sum).
    The wizard rolls the six scores one at a time with this."""
    r = rng or random.Random()
    return [_die(r, 6) for _ in range(3)]


def hit_die_sides(hit_die: str) -> int:
    """The die size of a ``1dS`` hit die (``"1d8"`` → 8)."""
    m = _NDS_RE.match(hit_die)
    if not m:
        raise ValueError(f"Invalid dice notation: {hit_die!r}")
    return int(m.group(2))


def hp_reroll_floor(sides: int, min_die: int) -> int:
    """Lowest result a hit die may keep: ``min_die`` (3 under "re-roll 1s & 2s"),
    or 1 when the die can't reach it."""
    return min_die if min_die <= sides else 1


def roll_die(sides: int, rng: Optional[random.Random] = None) -> int:
    """One die, recorded in the open tray. The wizard rolls hit dice one press
    at a time with this, so a 1 or 2 is shown and re-rolled by the player."""
    return _die(rng or random.Random(), sides)


def roll_hp(
    hit_die: str,
    rng: Optional[random.Random] = None,
    *,
    min_die: int = 1,
) -> int:
    """Roll HP from a hit die in one go, with an optional re-roll house rule.
    Used where the player doesn't roll (level-up, retainers); the creation
    wizard rolls a die per press with :func:`roll_die` instead.

    min_die > 1 -> any single-die result below ``min_die`` is re-rolled until it
                   lands at or above it ("re-roll 1s & 2s" uses 3). Silently
                   treated as 1 if the die can't reach ``min_die``.
    """
    m = _NDS_RE.match(hit_die)
    if not m:
        raise ValueError(f"Invalid dice notation: {hit_die!r}")
    n, s = int(m.group(1)), int(m.group(2))

    effective_min = min_die if min_die <= s else 1
    r = rng or random.Random()
    total = 0
    for _ in range(n):
        v = r.randint(1, s)
        while v < effective_min:
            v = r.randint(1, s)
        record(s, v)          # only the kept die is shown
        total += v
    return total
