import json
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from aose.web.spa import page

from aose.characters import shares
from aose.characters.storage import InvalidCharacterId, delete_character, list_character_ids, load_character, new_character_id, save_character
from aose.web.auth.workspace import current_uid
from aose.web.share_routes import gone
from aose.models import Ammunition, CharacterSpec, ItemInstance
from aose.engine import currency as _currency, dice, hp, spells as spell_engine
from aose.engine.currency import CurrencyError
from aose.engine.equip import WieldError
from aose.engine.energy_drain import energy_drain as _energy_drain
from aose.engine.leveling import (
    grant_xp as _grant_xp,
    level_up as _level_up,
    roll_pending_hp as _roll_pending_hp,
    confirm_level_up as _confirm_level_up,
    cancel_pending_level_up as _cancel_pending_level_up,
)
from aose.engine.enchant import (
    IncompatibleBase,
    UnknownEnchantment,
    add_free_enchanted as _add_free_enchanted,
)
from aose.engine.magic import (
    UnknownMagicItem,
    add_free_magic_item,
    effective_abilities,
    needs_instance,
    set_temp_ability_modifier as _set_temp_ability_modifier,
)
from aose.engine.shop import (
    REMOVE_MODES,
    InsufficientFunds,
    InsufficientGold,
    UnknownItem,
    add_free_container,
    add_free_item as shop_add_free_item,
    buy_container,
    buy_item as shop_buy_item,
    sell_container as shop_sell_container,
    shop_categories,
)
from aose.engine.features import one_handed_two_handed_weapons as _1h2h
from aose.engine.proficiency import (
    allowed_armor_ids,
    allowed_weapon_ids,
    base_armor_id,
    base_weapon_id,
    shields_allowed,
    specialisation_allowed,
    two_weapon_eligible,
)
from aose.engine.level_choices import proficiency_capacity, talent_capacities
from aose.engine import spell_sources as spell_source_engine
from aose.engine.spell_sources import SpellSourceError
from aose.engine import valuables as valuables_engine
from aose.engine.valuables import ValuableError
from aose.engine import possessions as possessions_engine
from aose.engine.possessions import PossessionError
from aose.engine import companions as companions_engine
from aose.engine.sources import content_enabled
from aose.engine.innate import (
    InnateError, reset_innate, restore_innate, spend_innate,
)
from aose.models import Ability, Ammunition, Weapon
from aose.sheet.view import build_sheet, spell_source_add_options
from aose.web.print_render import render_print_sheet

router = APIRouter()


# ---------------------------------------------------------------------------
# Carried-gp shims: bridge the old single-int gold API until all call sites
# are migrated to the CoinStack model.  Both helpers operate on the "carried"
# gp stack only — the shop-spendable balance.
# ---------------------------------------------------------------------------
from aose.models import CoinStack as _CoinStack
from aose.models.storage import StorageLocation as _SL
from pydantic import ValidationError as _ValidationError


def _loc(kind: str | None, id_: str | None) -> _SL:
    """Build a StorageLocation from form fields, mapping an invalid/empty kind to
    an HTTP 400 instead of letting Pydantic's ValidationError bubble up as a 500."""
    try:
        return _SL(kind=kind, id=id_)  # type: ignore[arg-type]
    except _ValidationError:
        raise HTTPException(400, f"invalid storage location {kind!r}")


def _get_gold(spec) -> int:
    """Return the count of carried gp (0 if none)."""
    for s in spec.coins:
        if s.denom == "gp" and s.location.kind == "carried":
            return s.count
    return 0


def _set_gold(spec, amount: int) -> None:
    """Replace (or create) the carried gp stack with ``amount``.
    Passing 0 removes the stack entirely."""
    carried = _SL(kind="carried")
    spec.coins = [s for s in spec.coins
                  if not (s.denom == "gp" and s.location == carried)]
    if amount > 0:
        spec.coins.append(_CoinStack(denom="gp", count=amount))



def _campaign_assignments(request):
    """Owner-only assignment labels for the character index and sheet."""
    uid = current_uid(request)
    if uid is None:
        return {}
    from aose.campaigns.service import CampaignService
    CampaignService(request.app.state.database)
    with request.app.state.database.connect() as conn:
        rows = conn.execute(
            'SELECT ch.id AS character_id,a.id,a.campaign_id,a.peer_shared,c.name,c.ruleset AS campaign_ruleset FROM assignments a '
            'JOIN characters ch ON ch.id=a.character_id JOIN campaigns c ON c.id=a.campaign_id '
            "WHERE ch.owner_uid=? AND c.status='active'", (uid,),
        ).fetchall()
    return {r['character_id']: dict(r) for r in rows}


LOCAL_PLAYER = "Local player"


def _csrf_or_none(request, uid):
    if uid is None:
        return None
    from aose.web.campaign_routes import csrf_token
    return csrf_token(request)


def sheet_identity(request, character_id, spec, owner_uid):
    """Player/Campaign header values; one source for the live sheet and print views."""
    player = LOCAL_PLAYER if owner_uid is None else ""
    found = None
    if owner_uid is not None:
        from aose.campaigns.service import CampaignService, campaign_identity
        from aose.web.auth.usernames import username_for
        db = request.app.state.database
        CampaignService(db)
        player = username_for(db, owner_uid) or ""
        with db.connect() as conn:
            found = campaign_identity(conn, character_id, current_uid(request))
    return {
        "assigned": found is not None,
        "player": player,
        "campaign": found["campaign"] if found else spec.campaign,
        "campaign_id": found["campaign_id"] if found else None,
        "is_referee": found["is_referee"] if found else False,
    }


def download_name(spec, character_id):
    """A header-safe download stem from the character's name (id if nothing survives)."""
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", spec.name or "")
    stem = re.sub(r"-{2,}", "-", stem)[:60].strip("-_")
    return stem or character_id


def _enchant_choices(game_data, ruleset=None):
    """Picker data: each enchantment with its compatible base items, sorted by kind then id."""
    from aose.engine.enchant import compatible_bases
    out = []
    for ench in sorted(game_data.enchantments.values(), key=lambda e: (e.kind, e.id)):
        if ruleset is not None and not content_enabled(ench.source, "magic_items", ruleset):
            continue
        bases = compatible_bases(ench, game_data)
        if not bases:
            continue
        out.append({
            "id": ench.id,
            "name_template": ench.name_template,
            "kind": ench.kind,
            "bases": [{"id": b.id, "name": b.name} for b in bases],
        })
    return out


def _character_summaries(characters_dir: Path, game_data, shared_ids=frozenset()):
    summaries = []
    for cid in list_character_ids(characters_dir):
        try:
            spec = load_character(cid, characters_dir)
        except Exception:
            continue
        class_name = "/".join(
            game_data.classes[e.class_id].name
            for e in spec.classes
            if e.class_id in game_data.classes
        )
        race = game_data.races.get(spec.race_id)
        summaries.append({
            "id": cid,
            "name": spec.name,
            "class_name": class_name,
            "race_name": race.name if race else "",
            "separate_race_class": spec.ruleset.separate_race_class,
            "shared": cid in shared_ids,
        })
    summaries.sort(key=lambda s: (s["name"].casefold(), s["id"]))
    return summaries


# ── Index ──────────────────────────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def index(request: Request):
    uid = current_uid(request)
    shared_ids = (
        shares.shared_character_ids(request.app.state.database, uid)
        if uid is not None
        else frozenset()
    )
    characters = _character_summaries(
        request.state.characters_dir, request.app.state.game_data, shared_ids
    )
    assignments = _campaign_assignments(request)
    for character in characters:
        character['campaign_assignment'] = assignments.get(character['id'])
    if uid is not None:
        from aose.web.campaign_routes import csrf_token
        campaign_csrf = csrf_token(request)
    else:
        campaign_csrf = None
    return page(request, "index", {"characters": characters, "campaign_csrf": campaign_csrf})


# ── Character sheet ────────────────────────────────────────────────────────

@router.get("/character/{character_id}", response_class=HTMLResponse)
async def character_sheet(request: Request, character_id: str):
    # Anonymous requests reach this route only for a bare /character/<id> GET
    # (see the auth middleware) and never get an owner workspace.
    owner = getattr(request.state, "characters_dir", None)
    try:
        if owner is None:
            raise FileNotFoundError(character_id)
        spec = load_character(character_id, owner)
    except (FileNotFoundError, InvalidCharacterId):
        if request.app.state.auth_config is None:
            raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")
        return _shared_sheet(request, character_id, signed_in=owner is not None)
    game_data = request.app.state.game_data
    sheet = build_sheet(spec, game_data)
    campaign_assignment = _campaign_assignments(request).get(character_id)
    if campaign_assignment:
        from aose.models import RuleSet
        policy = RuleSet.model_validate_json(campaign_assignment['campaign_ruleset'])
        # Effective rules keep prior choices playable. New-choice pickers use
        # the GM's canonical policy; the repository independently enforces it.
        groups = {group.id: group for entry in spec.classes
                  for group in game_data.classes[entry.class_id].feature_choices}
        sheet.level_choices = [cap for cap in sheet.level_choices
            if (cap.kind != 'proficiency' or policy.weapon_proficiency)
            and (cap.kind != 'talent' or not groups.get(cap.group_id)
                 or not groups[cap.group_id].requires_rule
                 or getattr(policy, groups[cap.group_id].requires_rule, False))]
        for group_id, options in sheet.talent_options.items():
            group = groups.get(group_id)
            if group is not None:
                allowed = {option.id for option in group.options
                           if not (option.excluded_when_rule and getattr(policy, option.excluded_when_rule, False))}
                sheet.talent_options[group_id] = [option for option in options if option['id'] in allowed]
        for block in sheet.spells:
            if not policy.cantrips:
                block.learnable = [spell for spell in block.learnable if spell.level != 0]
    uid = current_uid(request)
    shared = (
        shares.is_shared(request.app.state.database, uid, character_id)
        if uid is not None
        else False
    )
    from aose.engine import storage as _storage
    classes = [game_data.classes[e.class_id] for e in spec.classes
               if e.class_id in game_data.classes]
    return page(
        request, "sheet", {
            "sheet": sheet,
            "character_id": character_id,
            "sharing_available": uid is not None,
            "shared": shared,
            "campaign_assignment": campaign_assignment,
            "identity": sheet_identity(request, character_id, spec, uid),
            "campaign_csrf": _csrf_or_none(request, uid),
            # Equipment partial context (sheet-side: no starting-gold reroll).
            "gold": _get_gold(spec),
            "gold_locked": True,
            "magic_acquisition": True,
            "enchant_choices": _enchant_choices(game_data, spec.ruleset),
            "shop": shop_categories(
                game_data, spec.ruleset,
                allowed_weapons=allowed_weapon_ids(classes, game_data, spec.ruleset),
                allowed_armor=allowed_armor_ids(classes, game_data),
                allow_shields=shields_allowed(classes),
            ),
            "shop_allow_add": True,
            "remove_modes": REMOVE_MODES,
            "target_url_prefix": f"/character/{character_id}/equipment",
            "ammo_load_options": sheet.ammo_load_options,
            "ammo_url_prefix": f"/character/{character_id}",
            "show_gold_reroll": False,
            "coins": sheet.coins,
            "coins_url_prefix": f"/character/{character_id}",
            "move_targets": _storage.move_targets(spec, game_data),
            "inv_move_url": f"/character/{character_id}/inventory/move",
            "spell_source_add_options": spell_source_add_options(game_data, spec.ruleset),
            # Equipment drawer tabs: Documents + Treasure (gated on presence)
            "spell_sources": sheet.spell_sources,
            "valuables": sheet.valuables,
        },
    )


def _shared_sheet(request: Request, character_id: str, *, signed_in: bool):
    """Read-only render of someone else's shared character, by its one address.

    Loads by id only through ``shares.load_shared``: no owner handle is built,
    and the print template has no form, link or script to act with.
    """
    spec = shares.load_shared(request.app.state.database, character_id)
    if spec is None:
        if not signed_in:
            return RedirectResponse("/login", status_code=303)
        return gone()
    sheet = build_sheet(spec, request.app.state.game_data)
    identity = sheet_identity(request, character_id, spec,
                              shares.owner_uid(request.app.state.database, character_id))
    response = HTMLResponse(render_print_sheet(sheet, auto_print=False, shared_view=True,
                                               identity=identity))
    # A look via a public address, not something an intermediate cache or a
    # shared computer's browser should keep after the viewer leaves.
    response.headers["Cache-Control"] = "private, no-store"
    return response


# ── Delete character ───────────────────────────────────────────────────────

@router.post("/character/{character_id}/delete")
async def character_delete(request: Request, character_id: str):
    try:
        delete_character(character_id, request.state.characters_dir)
    except InvalidCharacterId:
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")
    return RedirectResponse("/", status_code=303)


# ── Print preview (browser print / Save as PDF) ────────────────────────────

@router.get("/character/{character_id}/print", response_class=HTMLResponse)
async def character_print(request: Request, character_id: str):
    """Return a standalone print-optimised HTML page.

    The page has ``onload="window.print()"`` so opening it in a browser
    immediately triggers the print dialog — choose *Save as PDF* there.
    """
    try:
        spec = load_character(character_id, request.state.characters_dir)
    except (FileNotFoundError, InvalidCharacterId):
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")
    sheet = build_sheet(spec, request.app.state.game_data)
    identity = sheet_identity(request, character_id, spec, current_uid(request))
    return HTMLResponse(content=render_print_sheet(sheet, auto_print=True, identity=identity))


# ── Server-side PDF (WeasyPrint, needs GTK3 on Windows) ───────────────────

@router.get("/character/{character_id}/pdf")
async def character_pdf(request: Request, character_id: str):
    """Download a server-generated PDF via WeasyPrint.

    Requires GTK3 native libraries on Windows — see ``aose/web/pdf.py`` for
    installation instructions.  Falls back gracefully with a 503 if
    WeasyPrint is unavailable.
    """
    from aose.web.pdf import import_error, is_available, render_pdf

    try:
        spec = load_character(character_id, request.state.characters_dir)
    except (FileNotFoundError, InvalidCharacterId):
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")

    if not is_available():
        raise HTTPException(
            status_code=503,
            detail=(
                "Server-side PDF is unavailable: WeasyPrint could not load GTK3 "
                f"native libraries ({import_error()}). "
                f"Use /character/{character_id}/print instead and choose "
                "'Save as PDF' in your browser's print dialog, OR install the "
                "GTK3 runtime from https://github.com/tschoonj/GTK-for-Windows-Runtime-Environment-Installer/releases"
            ),
        )

    sheet = build_sheet(spec, request.app.state.game_data)
    identity = sheet_identity(request, character_id, spec, current_uid(request))
    pdf_bytes = render_pdf(render_print_sheet(sheet, auto_print=False, identity=identity))
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{download_name(spec, character_id)}.pdf"'},
    )


# ── Advancement: grant XP and level up ────────────────────────────────────

def _load_spec_or_404(request: Request, character_id: str):
    try:
        return load_character(character_id, request.state.characters_dir)
    except (FileNotFoundError, InvalidCharacterId):
        raise HTTPException(status_code=404, detail=f"Character '{character_id}' not found")


# ── Character export ───────────────────────────────────────────────────────

@router.get("/character/{character_id}/export")
async def character_export(request: Request, character_id: str):
    """Download character as JSON."""
    from aose.engine.identify import export_spec
    spec = _load_spec_or_404(request, character_id)
    headers = {"Content-Disposition": f'attachment; filename="{download_name(spec, character_id)}.json"'}
    return Response(
        content=json.dumps(export_spec(spec, request.app.state.game_data).model_dump(mode="json"), indent=2),
        media_type="application/json",
        headers=headers,
    )


# ── Character import ──────────────────────────────────────────────────────

@router.post("/import")
async def character_import(request: Request, file: UploadFile = File(...)):
    """Upload and import a character from a JSON file."""
    raw = await file.read()
    try:
        spec = CharacterSpec.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid character file: {exc}")
    characters_dir = request.state.characters_dir
    cid = new_character_id()
    save_character(cid, spec, characters_dir)
    return RedirectResponse(url=f"/character/{cid}", status_code=303)


@router.post("/character/{character_id}/xp")
async def grant_xp(request: Request, character_id: str, amount: int = Form(...)):
    """Add or subtract XP.  Total XP is clamped at zero — leveling down is
    not modelled, so reducing XP below a class's threshold doesn't strip the
    level (the user can edit the JSON if they really need to)."""
    spec = _load_spec_or_404(request, character_id)
    _grant_xp(spec, request.app.state.game_data, amount)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/gold")
async def grant_gold(request: Request, character_id: str, amount: int = Form(...)):
    """Add or subtract gold.  Clamped at zero — negative balances aren't a
    thing in OSE, even if the GM claws back some treasure."""
    spec = _load_spec_or_404(request, character_id)
    _set_gold(spec, max(0, _get_gold(spec) + amount))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/coins/add")
async def add_coins(request: Request, character_id: str):
    """Add coins of one denomination at a location, clamped at zero."""
    from aose.engine import storage as _storage
    spec = _load_spec_or_404(request, character_id)
    form = await request.form()
    denom = form.get("denom", "")
    if denom not in _currency.RATES:
        raise HTTPException(400, f"unknown denomination {denom!r}")
    loc_kind = form.get("loc_kind", "carried") or "carried"
    loc_id = form.get("loc_id") or None
    try:
        count = int(form.get("count", 0))
    except (ValueError, TypeError):
        raise HTTPException(400, "count must be an integer")
    loc = _loc(loc_kind, loc_id)
    if count > 0:
        try:
            _storage.add_coins(spec, denom, count, loc)
        except _storage.StorageError as e:
            raise HTTPException(400, str(e))
    elif count < 0:
        # Clamped removal: remove as many as available, never below 0
        try:
            _storage.drop_coins(spec, denom, -count, loc)
        except _storage.StorageError as e:
            raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/coins/convert")
async def convert_coins(request: Request, character_id: str):
    """Make change between two denominations at a specific location."""
    from aose.engine import storage as _storage
    spec = _load_spec_or_404(request, character_id)
    form = await request.form()
    loc_kind = form.get("loc_kind", "carried") or "carried"
    loc_id = form.get("loc_id") or None
    frm = form.get("frm") or form.get("from_denom", "")
    to = form.get("to") or form.get("to_denom", "")
    try:
        count = int(form.get("count", 0))
    except (ValueError, TypeError):
        raise HTTPException(400, "count must be an integer")
    loc = _loc(loc_kind, loc_id)
    try:
        _storage.convert_coins(spec, loc, frm, to, count)
    except (CurrencyError, _storage.StorageError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/inventory/use-as-container")
async def inventory_use_as_container(request: Request, character_id: str):
    """Promote a loose Container item in the inventory to a ContainerInstance."""
    from aose.engine import storage as _storage
    spec = _load_spec_or_404(request, character_id)
    form = await request.form()
    owner = _loc(form.get("owner_kind", "carried"), form.get("owner_id") or None)
    try:
        _storage.use_as_container(spec, owner, form["item_id"], request.app.state.game_data)
    except (KeyError, _storage.StorageError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/inventory/move")
async def inventory_move(request: Request, character_id: str):
    """Single movement front door for every owned thing."""
    from aose.engine import storage as _storage
    spec = _load_spec_or_404(request, character_id)
    form = await request.form()
    category = form.get("category", "")
    ref_id = (form.get("item_id") or form.get("instance_id")
              or form.get("denom") or "")
    dest = _loc(form.get("dest_kind", "carried"), form.get("dest_id") or None)
    src = (_loc(form.get("src_kind"), form.get("src_id") or None)
           if form.get("src_kind") else None)
    raw = form.get("count")
    count = int(raw) if raw not in (None, "") else None
    try:
        _storage.move_thing(spec, category, ref_id, dest,
                            count=count, src=src,
                            data=request.app.state.game_data)
    except (KeyError, _storage.StorageError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


from aose.engine import inventory_actions as _ia


def _equip_gates(spec, data):
    classes = [data.classes[e.class_id] for e in spec.classes if e.class_id in data.classes]
    return dict(
        two_weapon=spec.ruleset.two_weapon_fighting,
        eligible=two_weapon_eligible(classes),
        gargantua_1h_2h=_1h2h(spec, data),
        allowed_weapons=allowed_weapon_ids(classes, data, spec.ruleset),
        allowed_armor=allowed_armor_ids(classes, data),
        allow_shields=shields_allowed(classes),
    )


@router.post("/character/{character_id}/inventory/equip")
async def inventory_equip(request: Request, character_id: str,
                          category: str = Form(...), instance_id: str = Form(...),
                          slot: str | None = Form(None)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        _ia.equip_thing(spec, category, instance_id, data=data, slot=slot,
                        **_equip_gates(spec, data))
    except (ValueError, WieldError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/inventory/unequip")
async def inventory_unequip(request: Request, character_id: str,
                            category: str = Form(...), instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        _ia.unequip_thing(spec, category, instance_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/inventory/sell")
async def inventory_sell(request: Request, character_id: str,
                         category: str = Form(...), instance_id: str = Form(...),
                         mode: str = Form(...), count: int | None = Form(None)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        _ia.sell_thing(spec, category, instance_id, mode, data, count=count)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/inventory/consume")
async def inventory_consume(request: Request, character_id: str,
                            category: str = Form("item"),
                            instance_id: str = Form(...)):
    """Remove exactly one unit of a stacking item (torch, ration, arrow)."""
    from aose.engine import storage as _storage
    spec = _load_spec_or_404(request, character_id)
    try:
        _storage.consume_item(spec, instance_id)
    except _storage.StorageError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/inventory/charge")
async def inventory_charge(request: Request, character_id: str,
                           category: str = Form(...), instance_id: str = Form(...),
                           op: str = Form("use")):
    spec = _load_spec_or_404(request, character_id)
    try:
        if op == "reset":
            _ia.reset_charges_thing(spec, category, instance_id)
        else:
            _ia.use_charge_thing(spec, category, instance_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/inventory/note")
async def inventory_note(request: Request, character_id: str,
                         category: str = Form(...), instance_id: str = Form(...),
                         note: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    try:
        _ia.set_note_thing(spec, category, instance_id, note)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/carrying-treasure")
async def set_carrying_treasure(request: Request, character_id: str,
                                value: str = Form(...)):
    """Flip the basic-encumbrance carrying-treasure toggle."""
    spec = _load_spec_or_404(request, character_id)
    spec.carrying_treasure = value.lower() in ("true", "1", "on", "yes")
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/equipment/tailored")
async def set_armor_tailored(request: Request, character_id: str,
                             value: str = Form(...)):
    """Flip whether the equipped tailorable body armour is fitted to the wearer."""
    spec = _load_spec_or_404(request, character_id)
    armor_inst = next((i for i in spec.items if i.equip == "armor"), None)
    if armor_inst is not None:
        armor_inst.tailored = value.lower() in ("true", "1", "on", "yes")
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/hp/damage")
async def hp_damage(request: Request, character_id: str, amount: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        spec.damage_taken = hp.apply_damage(spec, data, amount)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/hp/heal")
async def hp_heal(request: Request, character_id: str, amount: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        spec.damage_taken = hp.apply_healing(spec, data, amount)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/hp/set")
async def hp_set(request: Request, character_id: str, value: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    spec.damage_taken = hp.set_current_hp(spec, data, value)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/abilities/temp-modifier")
async def abilities_temp_modifier(request: Request, character_id: str,
                                  ability: str = Form(...), value: int = Form(...)):
    """Set (or clear, when value is 0) a temporary modifier on one ability.
    Replaces any prior modifier for that ability; never touches the real score."""
    from aose.models import Ability
    spec = _load_spec_or_404(request, character_id)
    try:
        ab = Ability(ability)
    except ValueError:
        raise HTTPException(400, f"Unknown ability {ability!r}")
    spec.temp_ability_modifiers = _set_temp_ability_modifier(
        spec.temp_ability_modifiers, ab, value,
    )
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/level-up/{class_id}")
async def level_up_class(request: Request, character_id: str, class_id: str):
    """Advance one class by a single level, rolling its hit die for the
    new HP.  Returns 400 if the character can't level (cap reached or XP
    short of the next threshold)."""
    spec = _load_spec_or_404(request, character_id)
    try:
        _level_up(spec, request.app.state.game_data, class_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/proficiency/add")
async def add_proficiency(request: Request, character_id: str,
                          weapon_id: str = Form(...),
                          specialise: bool = Form(False)):
    data = request.app.state.game_data
    spec = _load_spec_or_404(request, character_id)
    cap = proficiency_capacity(spec, data)
    if cap is None or cap.remaining <= 0:
        raise HTTPException(400, "No weapon-proficiency slots remaining.")
    classes = [data.classes[e.class_id] for e in spec.classes if e.class_id in data.classes]
    allowed = allowed_weapon_ids(classes, data, spec.ruleset)
    item = data.items.get(weapon_id)
    if not isinstance(item, Weapon) or base_weapon_id(item) != weapon_id:
        raise HTTPException(400, "Pick a base weapon type.")
    if allowed != "all" and weapon_id not in allowed:
        raise HTTPException(400, "Weapon not allowed for this class.")
    if specialise:
        if not specialisation_allowed(classes):
            raise HTTPException(400, "This class cannot specialise.")
        if cap.remaining < 2 and weapon_id not in spec.weapon_proficiencies:
            raise HTTPException(400, "Specialising a new weapon needs 2 slots.")
    if weapon_id not in spec.weapon_proficiencies:
        spec.weapon_proficiencies.append(weapon_id)
    if specialise and weapon_id not in spec.weapon_specialisations:
        spec.weapon_specialisations.append(weapon_id)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/talent/add")
async def add_talent(request: Request, character_id: str,
                     group_id: str = Form(...), option_id: str = Form(...),
                     param: str = Form("")):
    data = request.app.state.game_data
    spec = _load_spec_or_404(request, character_id)
    caps = {c.group_id: c for c in talent_capacities(spec, data)}
    cap = caps.get(group_id)
    if cap is None or cap.remaining <= 0:
        raise HTTPException(400, "No talent selections remaining.")
    group = next(
        (g for e in spec.classes if (cls := data.classes.get(e.class_id))
         for g in cls.feature_choices if g.id == group_id),
        None,
    )
    if group is None:
        raise HTTPException(400, "Unknown talent group.")
    opt = next((o for o in group.options if o.id == option_id), None)
    if opt is None:
        raise HTTPException(400, "Unknown talent.")
    if opt.excluded_when_rule and getattr(spec.ruleset, opt.excluded_when_rule, False):
        raise HTTPException(400, "That talent is unavailable under the current rules.")
    chosen = list(spec.feature_choices.get(group_id, []))
    if option_id in chosen:
        raise HTTPException(400, "Talent already taken.")
    raw = (param or "").strip()
    if opt.param is not None and not raw:
        raise HTTPException(400, f"{opt.name}: choose {opt.param.label}.")
    chosen.append(option_id)
    spec.feature_choices[group_id] = chosen
    if opt.param is not None:
        if opt.param.kind == "weapon":
            if raw not in spec.weapon_specialisations:
                spec.weapon_specialisations.append(raw)
        else:
            spec.choice_params[option_id] = raw
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/level-up/{class_id}/roll")
async def level_up_roll(request: Request, character_id: str, class_id: str):
    """Roll the new level's hit die into ``spec.pending_level_up[class_id]``
    without advancing the class.  400 if the roll is rejected (XP short, at
    max, at/beyond name level, or Strict-Mode lock)."""
    spec = _load_spec_or_404(request, character_id)
    try:
        _roll_pending_hp(spec, request.app.state.game_data, class_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}#modal-levelup-{class_id}", status_code=303)


@router.post("/character/{character_id}/level-up/{class_id}/confirm")
async def level_up_confirm(request: Request, character_id: str, class_id: str):
    """Commit a pending level-up: apply the pending HP roll (sub-name-level)
    or just bump the level (at/beyond name level)."""
    spec = _load_spec_or_404(request, character_id)
    try:
        _confirm_level_up(spec, request.app.state.game_data, class_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/level-up/{class_id}/cancel")
async def level_up_cancel(request: Request, character_id: str, class_id: str):
    """Idempotently clear any pending HP roll for this class."""
    spec = _load_spec_or_404(request, character_id)
    _cancel_pending_level_up(spec, class_id)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/energy-drain")
async def energy_drain_route(request: Request, character_id: str,
                             levels: int = Form(...),
                             xp_mode: str = Form("new_min")):
    """Permanently drain experience levels LIFO (GM action). Removes the
    matching Hit Dice and now-inaccessible spells, resets XP per ``xp_mode``,
    and kills the character if the loss would drop them below level 1.
    Returns 400 on invalid input (levels < 1, unknown xp_mode, or midpoint
    with more than one level)."""
    spec = _load_spec_or_404(request, character_id)
    try:
        _energy_drain(spec, request.app.state.game_data, levels, xp_mode)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Equipment management on the live sheet ────────────────────────────────

@router.post("/character/{character_id}/equipment/buy")
async def equipment_buy(request: Request, character_id: str,
                        item_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    game_data = request.app.state.game_data
    item = game_data.items.get(item_id)
    from aose.models import Animal, Container, Vehicle
    try:
        if isinstance(item, Container):
            spec.containers, new_gold = buy_container(
                spec.containers, _get_gold(spec), item_id, game_data,
            )
            _set_gold(spec, new_gold)
        elif isinstance(item, Animal):
            # Animals are roster instances, not carried inventory.
            spec.animals, new_gold = companions_engine.buy_animal(
                spec.animals, _get_gold(spec), item_id, game_data,
            )
            _set_gold(spec, new_gold)
        elif isinstance(item, Vehicle):
            # Vehicles are roster instances; hull_max resolves at purchase.
            spec.vehicles, new_gold = companions_engine.buy_vehicle(
                spec.vehicles, _get_gold(spec), item_id, game_data,
            )
            _set_gold(spec, new_gold)
        else:
            shop_buy_item(spec, item_id, game_data)
    except (UnknownItem, InsufficientFunds, InsufficientGold, ValueError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/equipment/add")
async def equipment_add(request: Request, character_id: str,
                        item_id: str = Form(...)):
    """Add an item to inventory without spending gold — covers GM-given gear,
    found loot, and similar off-ledger acquisitions."""
    spec = _load_spec_or_404(request, character_id)
    game_data = request.app.state.game_data
    item = game_data.items.get(item_id)
    from aose.models import Animal, Container, Vehicle
    try:
        if needs_instance(item):
            spec.magic_items = add_free_magic_item(spec.magic_items, item_id, game_data)
        elif isinstance(item, Container):
            spec.containers = add_free_container(spec.containers, item_id, game_data)
        elif isinstance(item, Animal):
            spec.animals = companions_engine.add_free_animal(spec.animals, item_id, game_data)
        elif isinstance(item, Vehicle):
            spec.vehicles = companions_engine.add_free_vehicle(spec.vehicles, item_id, game_data)
        else:
            shop_add_free_item(spec, item_id, game_data)
    except (UnknownItem, UnknownMagicItem, ValueError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)



@router.post("/character/{character_id}/equipment/remove-container")
async def equipment_remove_container(request: Request, character_id: str,
                                     instance_id: str = Form(...),
                                     mode: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        shop_sell_container(spec, instance_id, mode, request.app.state.game_data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Enchanted item actions (sheet-only) ────────────────────────────────────

@router.post("/character/{character_id}/equipment/add-enchanted")
async def equipment_add_enchanted(request: Request, character_id: str,
                                  base_id: str = Form(...),
                                  enchantment_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        _add_free_enchanted(spec, base_id, enchantment_id, request.app.state.game_data)
    except (UnknownEnchantment, IncompatibleBase, ValueError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Spell management on the live sheet ─────────────────────────────────────

def _find_class_entry(spec, class_id: str) -> int:
    for i, e in enumerate(spec.classes):
        if e.class_id == class_id:
            return i
    raise HTTPException(400, f"Character has no class {class_id!r}")


# Each spell / power / innate / spell-source route below also answers under
# /character/{id}/retainer/{rid}/…: the same action on that retainer's own spec
# (embedded in the PC's), saved with the PC and redirected to the PC's sheet.
_RET = "/character/{character_id}/retainer/{retainer_id}"


def _caster(spec, retainer_id: str | None):
    """The spec a spell action acts on: the PC's, or one of their retainers'."""
    if retainer_id is None:
        return spec
    for r in spec.retainers:
        if r.id == retainer_id:
            return r.spec
    raise HTTPException(404, "No such retainer")


@router.post("/character/{character_id}/spells/learn")
@router.post(_RET + "/spells/learn")
async def sheet_spell_learn(request: Request, character_id: str, retainer_id: str | None = None,
                            class_id: str = Form(...), spell_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    data = request.app.state.game_data
    idx = _find_class_entry(who, class_id)
    try:
        who.classes[idx] = spell_engine.learn(
            who.classes[idx], data.classes[class_id], data, who.ruleset, spell_id,
            int_score=int(effective_abilities(who, data)[Ability.INT]),
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spells/forget")
@router.post(_RET + "/spells/forget")
async def sheet_spell_forget(request: Request, character_id: str, retainer_id: str | None = None,
                             class_id: str = Form(...), spell_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    idx = _find_class_entry(who, class_id)
    try:
        who.classes[idx] = spell_engine.forget(who.classes[idx], spell_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spells/assign")
@router.post(_RET + "/spells/assign")
async def sheet_spell_assign(request: Request, character_id: str, retainer_id: str | None = None,
                             class_id: str = Form(...), level: int = Form(...),
                             spell_id: str = Form(...), reversed: str = Form("false")):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    data = request.app.state.game_data
    idx = _find_class_entry(who, class_id)
    rev = reversed.lower() in ("true", "1", "on", "yes")
    try:
        who.classes[idx] = spell_engine.assign_slot(
            who.classes[idx], data.classes[class_id], data, level, spell_id, rev,
            ruleset=who.ruleset,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spells/cast")
@router.post(_RET + "/spells/cast")
async def sheet_spell_cast(request: Request, character_id: str, retainer_id: str | None = None,
                           class_id: str = Form(...), slot_index: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    idx = _find_class_entry(who, class_id)
    try:
        who.classes[idx] = spell_engine.cast_slot(who.classes[idx], slot_index)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spells/restore")
@router.post(_RET + "/spells/restore")
async def sheet_spell_restore(request: Request, character_id: str, retainer_id: str | None = None,
                              class_id: str = Form(...), slot_index: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    idx = _find_class_entry(who, class_id)
    try:
        who.classes[idx] = spell_engine.restore_slot(who.classes[idx], slot_index)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spells/clear")
@router.post(_RET + "/spells/clear")
async def sheet_spell_clear(request: Request, character_id: str, retainer_id: str | None = None,
                            class_id: str = Form(...), slot_index: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    idx = _find_class_entry(who, class_id)
    try:
        who.classes[idx] = spell_engine.clear_slot(who.classes[idx], slot_index)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Mental powers on the live sheet ────────────────────────────────────────

@router.post("/character/{character_id}/powers/learn")
@router.post(_RET + "/powers/learn")
async def sheet_power_learn(request: Request, character_id: str, retainer_id: str | None = None,
                            class_id: str = Form(...), power_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    data = request.app.state.game_data
    idx = _find_class_entry(who, class_id)
    try:
        who.classes[idx] = spell_engine.learn(
            who.classes[idx], data.classes[class_id], data, who.ruleset, power_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/powers/forget")
@router.post(_RET + "/powers/forget")
async def sheet_power_forget(request: Request, character_id: str, retainer_id: str | None = None,
                             class_id: str = Form(...), power_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    idx = _find_class_entry(who, class_id)
    try:
        who.classes[idx] = spell_engine.forget(who.classes[idx], power_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


def _power_pool_op(request: Request, character_id: str, retainer_id, class_id: str, op):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    idx = _find_class_entry(who, class_id)
    try:
        who.classes[idx] = op(who.classes[idx])
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/powers/spend")
@router.post(_RET + "/powers/spend")
async def sheet_power_spend(request: Request, character_id: str, retainer_id: str | None = None,
                            class_id: str = Form(...)):
    return _power_pool_op(request, character_id, retainer_id, class_id, spell_engine.spend_power)


@router.post("/character/{character_id}/powers/restore")
@router.post(_RET + "/powers/restore")
async def sheet_power_restore(request: Request, character_id: str, retainer_id: str | None = None,
                              class_id: str = Form(...)):
    return _power_pool_op(request, character_id, retainer_id, class_id, spell_engine.restore_power)


@router.post("/character/{character_id}/powers/reset")
@router.post(_RET + "/powers/reset")
async def sheet_power_reset(request: Request, character_id: str, retainer_id: str | None = None,
                            class_id: str = Form(...)):
    return _power_pool_op(request, character_id, retainer_id, class_id, spell_engine.reset_powers)


# ── Innate daily-use abilities ─────────────────────────────────────────────

@router.post("/character/{character_id}/innate/spend")
@router.post(_RET + "/innate/spend")
async def sheet_innate_spend(request: Request, character_id: str, retainer_id: str | None = None,
                             ability_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    try:
        who.innate_uses = spend_innate(who, ability_id, request.app.state.game_data).innate_uses
    except InnateError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/innate/restore")
@router.post(_RET + "/innate/restore")
async def sheet_innate_restore(request: Request, character_id: str, retainer_id: str | None = None,
                               ability_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    who.innate_uses = restore_innate(who, ability_id).innate_uses
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/innate/reset")
@router.post(_RET + "/innate/reset")
async def sheet_innate_reset(request: Request, character_id: str, retainer_id: str | None = None):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    who.innate_uses = reset_innate(who).innate_uses
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Spell books & scrolls on the live sheet ────────────────────────────────

@router.post("/character/{character_id}/spell-sources/add")
async def sheet_spell_source_add(request: Request, character_id: str):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    form = await request.form()
    kind = form.get("kind", "scroll")
    caster_type = form.get("caster_type", "arcane")
    name = form.get("name", "")
    # list_id pins membership to one list — only meaningful for a spellbook. A
    # scroll spans a whole magic type (arcane/divine), so its hidden list <select>
    # value must be ignored; honouring it wrongly rejects off-list spells.
    list_id = (form.get("list_id", "") or None) if kind == "spellbook" else None
    language = form.get("language", "Common")
    spell_ids = form.getlist("spell_ids")
    try:
        spec.spell_sources = spell_source_engine.add_spell_source(
            spec.spell_sources, kind, caster_type, spell_ids, data,
            name=name, list_id=list_id, language=language,
        )
    except (SpellSourceError, ValueError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spell-sources/remove")
@router.post(_RET + "/spell-sources/remove")
async def sheet_spell_source_remove(request: Request, character_id: str, retainer_id: str | None = None,
                                    instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    try:
        who.spell_sources = spell_source_engine.remove_spell_source(
            who.spell_sources, instance_id)
    except SpellSourceError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spell-sources/cast")
@router.post(_RET + "/spell-sources/cast")
async def sheet_spell_source_cast(request: Request, character_id: str, retainer_id: str | None = None,
                                  instance_id: str = Form(...),
                                  spell_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    data = request.app.state.game_data
    source = next((s for s in who.spell_sources if s.instance_id == instance_id), None)
    if source is None:
        raise HTTPException(400, f"No spell document with id {instance_id!r}")
    if not spell_source_engine.can_cast_scroll(source, who, data):
        raise HTTPException(400, "This character cannot cast from that scroll")
    try:
        who.spell_sources = spell_source_engine.cast_from_scroll(
            who.spell_sources, instance_id, spell_id)
    except SpellSourceError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spell-sources/copy")
@router.post(_RET + "/spell-sources/copy")
async def sheet_spell_source_copy(request: Request, character_id: str, retainer_id: str | None = None,
                                  instance_id: str = Form(...),
                                  class_id: str = Form(...),
                                  spell_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    data = request.app.state.game_data
    idx = _find_class_entry(who, class_id)
    eff_int = effective_abilities(who, data)[Ability.INT]
    try:
        entry, sources, _success = spell_source_engine.copy_spell(
            who.classes[idx], data.classes[class_id], data, who.ruleset,
            eff_int, who.spell_sources, instance_id, spell_id,
        )
    except SpellSourceError as e:
        raise HTTPException(400, str(e))
    who.classes[idx] = entry
    who.spell_sources = sources
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/spell-sources/read")
@router.post(_RET + "/spell-sources/read")
async def sheet_spell_source_read(request: Request, character_id: str, retainer_id: str | None = None,
                                  instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    who = _caster(spec, retainer_id)
    data = request.app.state.game_data
    try:
        classes, sources = spell_source_engine.decipher_source(who, data, instance_id)
    except SpellSourceError as e:
        raise HTTPException(400, str(e))
    who.classes = classes
    who.spell_sources = sources
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Rest ──────────────────────────────────────────────────────────────────

def _apply_rest_mode(entry, mode: str):
    """Apply a rest spell-option to one class entry, and refresh the mental-power
    daily pool (a new day).  Non-casters/non-mental: pool reset is a no-op."""
    entry = spell_engine.reset_powers(entry)
    if mode == "restore":
        return spell_engine.restore_all_slots(entry)
    if mode == "clear":
        return spell_engine.clear_all_slots(entry)
    if mode == "keep":
        return entry
    raise HTTPException(400, f"Unknown rest mode {mode!r}")


def _rest_spells(spec, data, mode: str):
    """A new day's spells, powers and innate uses for the PC and every living
    retainer (the company rests together). Healing stays the PC's own: a
    retainer's hit points are kept by hand on their sheet."""
    spec.classes = [_apply_rest_mode(e, mode) for e in spec.classes]
    spec = reset_innate(spec)
    for r in spec.retainers:
        if not hp.is_dead(r.spec, data):
            r.spec.classes = [_apply_rest_mode(e, mode) for e in r.spec.classes]
            r.spec.innate_uses = {}
    return spec


@router.post("/character/{character_id}/rest/night")
async def rest_night(request: Request, character_id: str, mode: str = Form("restore")):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    if hp.is_dead(spec, data):
        raise HTTPException(400, "A dead character cannot rest")
    spec = _rest_spells(spec, data, mode)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/rest/full-day/roll")
async def rest_full_day_roll(request: Request, character_id: str):
    spec = _load_spec_or_404(request, character_id)
    if hp.is_dead(spec, request.app.state.game_data):
        raise HTTPException(400, "A dead character cannot rest")
    if spec.ruleset.strict_mode and spec.pending_rest_heal is not None:
        raise HTTPException(400, "Healing roll is already locked (Strict Mode)")
    spec.pending_rest_heal = dice.roll("1d3")
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}#modal-rest", status_code=303)


@router.post("/character/{character_id}/rest/full-day")
async def rest_full_day(request: Request, character_id: str,
                        mode: str = Form("restore")):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    if hp.is_dead(spec, data):
        raise HTTPException(400, "A dead character cannot rest")
    if spec.pending_rest_heal is None:
        raise HTTPException(400, "Roll the healing die first")
    spec = _rest_spells(spec, data, mode)
    try:
        spec.damage_taken = hp.apply_healing(spec, data, spec.pending_rest_heal)
    except ValueError as e:
        raise HTTPException(400, str(e))
    spec.pending_rest_heal = None
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Ammunition management on the live sheet ───────────────────────────────

@router.post("/character/{character_id}/ammo/add")
async def ammo_add(request: Request, character_id: str,
                   base_id: str = Form(...), enchantment_id: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        if enchantment_id:
            from aose.engine.enchant import is_compatible
            base = data.items.get(base_id)
            if not isinstance(base, Ammunition):
                raise ValueError(f"{base_id!r} is not ammunition")
            ench = data.enchantments.get(enchantment_id)
            if ench is None:
                raise ValueError(f"{enchantment_id!r} is not an enchantment")
            if not is_compatible(base, ench):
                raise ValueError(f"{base_id!r} is not compatible with {enchantment_id!r}")
            spec.items.append(ItemInstance(
                instance_id=uuid.uuid4().hex,
                catalog_id=base_id,
                enchantment_id=enchantment_id,
                count=1,
            ))
        else:
            shop_add_free_item(spec, base_id, data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/ammo/adjust")
async def ammo_adjust(request: Request, character_id: str,
                      instance_id: str = Form(...), delta: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    inst = next((i for i in spec.items if i.instance_id == instance_id), None)
    if inst is None:
        raise HTTPException(400, f"No item {instance_id!r}")
    new_count = inst.count + delta
    if new_count <= 0:
        spec.items = [i for i in spec.items if i.instance_id != instance_id]
        for wi in spec.items:
            if wi.loaded_ammo_id == instance_id:
                wi.loaded_ammo_id = None
    else:
        inst.count = new_count
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/ammo/remove")
async def ammo_remove(request: Request, character_id: str,
                      instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    if not any(i.instance_id == instance_id for i in spec.items):
        raise HTTPException(400, f"No item {instance_id!r}")
    spec.items = [i for i in spec.items if i.instance_id != instance_id]
    for wi in spec.items:
        if wi.loaded_ammo_id == instance_id:
            wi.loaded_ammo_id = None
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/ammo/load")
async def ammo_load(request: Request, character_id: str,
                    weapon_instance_id: str = Form(...),
                    ammo_instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    weapon_inst = next((i for i in spec.items if i.instance_id == weapon_instance_id), None)
    if weapon_inst is None:
        raise HTTPException(400, f"No weapon {weapon_instance_id!r}")
    ammo_inst = next((i for i in spec.items
                      if i.instance_id == ammo_instance_id and i.count > 0), None)
    if ammo_inst is None:
        raise HTTPException(400, f"No ammo {ammo_instance_id!r}")
    weapon_inst.loaded_ammo_id = ammo_instance_id
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/ammo/unload")
async def ammo_unload(request: Request, character_id: str,
                      weapon_instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    weapon_inst = next((i for i in spec.items if i.instance_id == weapon_instance_id), None)
    if weapon_inst is None:
        raise HTTPException(400, f"No weapon {weapon_instance_id!r}")
    weapon_inst.loaded_ammo_id = None
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


def _truthy(value: str) -> bool:
    return str(value).lower() in ("1", "true", "on", "yes")


def _treasure_world(spec, instance_id: str):
    """The record (PC or retainer) holding gem/jewellery ``instance_id``: a
    retainer's treasure is theirs, so selling it pays them."""
    from aose.engine.storage import StorageError, treasure_world
    try:
        return treasure_world(spec, instance_id)
    except StorageError as e:
        raise ValuableError(str(e))


@router.post("/character/{character_id}/gems/add")
async def sheet_gem_add(request: Request, character_id: str):
    # Read form manually: the template sends two "value" fields (dropdown + custom
    # number).  Take the last non-empty one so the custom box overrides the dropdown
    # when filled, and the dropdown wins when the custom box is left blank.
    spec = _load_spec_or_404(request, character_id)
    form = await request.form()
    raw_values = [v for v in form.getlist("value") if str(v).strip()]
    try:
        value = int(raw_values[-1]) if raw_values else 0
        count = int(form.get("count", 1) or 1)
        label = str(form.get("label", "") or "")
        spec.gems = valuables_engine.add_gem(spec.gems, value, count, label)
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/gems/adjust")
async def sheet_gem_adjust(request: Request, character_id: str,
                           instance_id: str = Form(...), delta: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        w = _treasure_world(spec, instance_id)
        w.gems = valuables_engine.adjust_gem_count(w.gems, instance_id, delta)
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/gems/sell")
async def sheet_gem_sell(request: Request, character_id: str,
                         instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        w = _treasure_world(spec, instance_id)
        w.gems, new_gold = valuables_engine.sell_gem(
            w.gems, _get_gold(w), instance_id)
        _set_gold(w, new_gold)
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/gems/sell-all")
async def sheet_gem_sell_all(request: Request, character_id: str,
                             instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        w = _treasure_world(spec, instance_id)
        w.gems, new_gold = valuables_engine.sell_gem_all(
            w.gems, _get_gold(w), instance_id)
        _set_gold(w, new_gold)
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/gems/remove")
async def sheet_gem_remove(request: Request, character_id: str,
                           instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        w = _treasure_world(spec, instance_id)
        w.gems = valuables_engine.remove_gem(w.gems, instance_id)
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/jewellery/add")
async def sheet_jewellery_add(request: Request, character_id: str,
                              mode: str = Form("set"), value: int = Form(0),
                              damaged: str = Form(""), label: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    if mode == "random":
        value = valuables_engine.roll_jewellery_value()
    try:
        spec.jewellery = valuables_engine.add_jewellery(
            spec.jewellery, value, _truthy(damaged), label)
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/jewellery/toggle-damaged")
async def sheet_jewellery_toggle_damaged(request: Request, character_id: str,
                                         instance_id: str = Form(...),
                                         damaged: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    try:
        w = _treasure_world(spec, instance_id)
        w.jewellery = valuables_engine.set_jewellery_damaged(
            w.jewellery, instance_id, _truthy(damaged))
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/jewellery/sell")
async def sheet_jewellery_sell(request: Request, character_id: str,
                               instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        w = _treasure_world(spec, instance_id)
        w.jewellery, new_gold = valuables_engine.sell_jewellery(
            w.jewellery, _get_gold(w), instance_id)
        _set_gold(w, new_gold)
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/jewellery/remove")
async def sheet_jewellery_remove(request: Request, character_id: str,
                                 instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        w = _treasure_world(spec, instance_id)
        w.jewellery = valuables_engine.remove_jewellery(
            w.jewellery, instance_id)
    except ValuableError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/possessions/add")
async def sheet_possession_add(request: Request, character_id: str,
                               text: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    spec.other_possessions = possessions_engine.add_possession(
        spec.other_possessions, text)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/possessions/remove")
async def sheet_possession_remove(request: Request, character_id: str,
                                  index: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    try:
        spec.other_possessions = possessions_engine.remove_possession(
            spec.other_possessions, index)
    except PossessionError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/notes/set")
async def sheet_notes_set(request: Request, character_id: str,
                          notes: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    spec.notes = notes
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


NAME_MAX = 80


@router.post("/character/{character_id}/name")
async def sheet_name_set(request: Request, character_id: str, name: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    name = name.strip()
    if not name or len(name) > NAME_MAX:
        raise HTTPException(400, f"A name must contain between 1 and {NAME_MAX} characters.")
    spec.name = name
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/campaign")
async def sheet_campaign_set(request: Request, character_id: str, campaign: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    campaign = campaign.strip()
    if len(campaign) > NAME_MAX:
        raise HTTPException(400, f"A campaign name may be at most {NAME_MAX} characters.")
    if sheet_identity(request, character_id, spec, current_uid(request))["assigned"]:
        raise HTTPException(409, "This character is in a campaign; its campaign name comes from there.")
    spec.campaign = campaign
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Companions & Holdings: animals ─────────────────────────────────────────

def _refuse_loaded_carrier(spec: CharacterSpec, kind: str, instance_id: str, data) -> None:
    """Selling or releasing an animal/vehicle that still holds things would strand
    them at a location that no longer exists: refuse, naming what to do."""
    from aose.engine.storage import holdings_count
    n = holdings_count(spec, _SL(kind=kind, id=instance_id))
    if n:
        roster = spec.animals if kind == "animal" else spec.vehicles
        inst = next((x for x in roster if x.instance_id == instance_id), None)
        cat = data.items.get(inst.catalog_id) if inst else None
        label = (inst.name if inst and inst.name else (cat.name if cat else kind))
        raise HTTPException(
            400, f"{label} still carries {n} thing{'s' if n != 1 else ''} — "
                 f"move them off first.")


@router.post("/character/{character_id}/animal/buy")
async def animal_buy(request: Request, character_id: str, item_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        spec.animals, new_gold = companions_engine.buy_animal(
            spec.animals, _get_gold(spec), item_id, data)
        _set_gold(spec, new_gold)
    except (ValueError,) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/animal/remove")
async def animal_remove(request: Request, character_id: str,
                        instance_id: str = Form(...), mode: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    _refuse_loaded_carrier(spec, "animal", instance_id, data)
    try:
        # Worn barding comes back to the PC rather than leaving with the animal.
        spec.items, spec.animals = companions_engine.clear_armor(
            spec.items, spec.animals, instance_id, data)
        spec.animals, new_gold = companions_engine.remove_animal(
            spec.animals, _get_gold(spec), instance_id, mode, data)
        _set_gold(spec, new_gold)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/animal/{instance_id}/rename")
async def animal_rename(request: Request, character_id: str, instance_id: str,
                        name: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    for i, a in enumerate(spec.animals):
        if a.instance_id == instance_id:
            spec.animals[i] = a.model_copy(update={"name": name})
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/animal/{instance_id}/hp")
async def animal_hp(request: Request, character_id: str, instance_id: str,
                    delta: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    for i, a in enumerate(spec.animals):
        if a.instance_id == instance_id:
            catalog = data.items.get(a.catalog_id)
            cap = catalog.hp if catalog else 0
            new_dmg = min(max(0, a.hp_damage - delta), cap)
            spec.animals[i] = a.model_copy(update={"hp_damage": new_dmg})
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/animal/{instance_id}/armor")
async def animal_armor(request: Request, character_id: str, instance_id: str,
                       armor_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        if armor_id == "":
            spec.items, spec.animals = companions_engine.clear_armor(
                spec.items, spec.animals, instance_id, data)
        else:
            spec.items, spec.animals = companions_engine.assign_armor(
                spec.items, spec.animals, instance_id, armor_id, data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/animal/{instance_id}/unequip")
async def animal_unequip(request: Request, character_id: str, instance_id: str):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        spec.items, spec.animals = companions_engine.clear_armor(
            spec.items, spec.animals, instance_id, data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Companions & Holdings: vehicles ────────────────────────────────────────

@router.post("/character/{character_id}/vehicle/buy")
async def vehicle_buy(request: Request, character_id: str, item_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    try:
        spec.vehicles, new_gold = companions_engine.buy_vehicle(
            spec.vehicles, _get_gold(spec), item_id, data)
        _set_gold(spec, new_gold)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/vehicle/remove")
async def vehicle_remove(request: Request, character_id: str,
                         instance_id: str = Form(...), mode: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    _refuse_loaded_carrier(spec, "vehicle", instance_id, data)
    try:
        spec.vehicles, new_gold = companions_engine.remove_vehicle(
            spec.vehicles, _get_gold(spec), instance_id, mode, data)
        _set_gold(spec, new_gold)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/vehicle/{instance_id}/rename")
async def vehicle_rename(request: Request, character_id: str, instance_id: str,
                         name: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    for i, v in enumerate(spec.vehicles):
        if v.instance_id == instance_id:
            spec.vehicles[i] = v.model_copy(update={"name": name})
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/vehicle/{instance_id}/hull")
async def vehicle_hull(request: Request, character_id: str, instance_id: str,
                       delta: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    for i, v in enumerate(spec.vehicles):
        if v.instance_id == instance_id:
            new_dmg = min(max(0, v.hull_damage - delta), v.hull_max)
            spec.vehicles[i] = v.model_copy(update={"hull_damage": new_dmg})
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/vehicle/{instance_id}/extra-animals")
async def vehicle_extra_animals(request: Request, character_id: str,
                                instance_id: str, on: bool = Form(False)):
    spec = _load_spec_or_404(request, character_id)
    for i, v in enumerate(spec.vehicles):
        if v.instance_id == instance_id:
            spec.vehicles[i] = v.model_copy(update={"extra_animals": on})
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


# ── Retainer routes ────────────────────────────────────────────────────────

from aose.engine import retainers as retainers_engine
from aose.engine.sources import class_allowed_for_race, class_level_cap


@router.post("/character/{character_id}/retainer/add")
async def retainer_add(request: Request, character_id: str,
                       name: str = Form(...), class_id: str = Form(...),
                       level: int = Form(1), race_id: str = Form("human"),
                       alignment: str = Form("neutral")):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    rs = spec.ruleset
    pc_level = max((e.level for e in spec.classes), default=1)
    if class_id != "normal_human" and level > pc_level:
        raise HTTPException(400, "A retainer may not exceed your level")

    if class_id not in retainers_engine.retainer_class_ids(spec, data):
        raise HTTPException(400, f"{class_id!r} is not available to hire")
    from aose.engine.alignment import allowed_alignments
    if alignment not in allowed_alignments([data.classes[class_id]]):
        raise HTTPException(
            400, f"A {data.classes[class_id].name} may not be of {alignment} alignment")

    if rs.separate_race_class and class_id != "normal_human":
        race = data.races.get(race_id)
        if race is None:
            raise HTTPException(400, f"Unknown race {race_id!r}")
        if not class_allowed_for_race(class_id, race, rs):
            raise HTTPException(
                400, f"{race.name} may not be a {data.classes[class_id].name}")
        cap = class_level_cap(race, class_id, rs)
        if cap is not None and level > cap:
            raise HTTPException(
                400, f"{race.name} {data.classes[class_id].name} is capped at level {cap}")

    try:
        ret = retainers_engine.generate_retainer(
            name=name, class_ids=[class_id], level=level, race_id=race_id,
            alignment=alignment, hiring_spec=spec, data=data)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))
    spec.retainers.append(ret)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/remove")
async def retainer_remove(request: Request, character_id: str, retainer_id: str):
    spec = _load_spec_or_404(request, character_id)
    spec.retainers = [r for r in spec.retainers if r.id != retainer_id]
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/hp")
async def retainer_hp(request: Request, character_id: str, retainer_id: str,
                      delta: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    for r in spec.retainers:
        if r.id == retainer_id:
            new_current = hp.current_hp(r.spec, data) + delta
            r.spec.damage_taken = hp.set_current_hp(r.spec, data, new_current)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/loyalty")
async def retainer_loyalty(request: Request, character_id: str, retainer_id: str,
                           value: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    for r in spec.retainers:
        if r.id == retainer_id:
            r.loyalty = value
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/role")
async def retainer_role(request: Request, character_id: str, retainer_id: str,
                        role: str = Form("")):
    spec = _load_spec_or_404(request, character_id)
    for r in spec.retainers:
        if r.id == retainer_id:
            r.role = role
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/xp")
async def retainer_xp(request: Request, character_id: str, retainer_id: str,
                      amount: int = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    for r in spec.retainers:
        if r.id == retainer_id:
            retainers_engine.grant_retainer_xp(r, data, amount)
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/levelup")
async def retainer_levelup(request: Request, character_id: str, retainer_id: str,
                           class_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    for r in spec.retainers:
        if r.id == retainer_id:
            try:
                _level_up(r.spec, data, class_id)
            except ValueError as e:
                raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/promote")
async def retainer_promote(request: Request, character_id: str, retainer_id: str,
                           class_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    for r in spec.retainers:
        if r.id == retainer_id:
            try:
                retainers_engine.promote_normal_human(r, class_id, data)
            except ValueError as e:
                raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/unequip")
async def retainer_unequip(request: Request, character_id: str, retainer_id: str,
                           category: str = Form("item"), instance_id: str = Form(...)):
    spec = _load_spec_or_404(request, character_id)
    owner = _SL(kind="retainer", id=retainer_id)
    try:
        _ia.unequip_thing(spec, category, instance_id, owner=owner)
    except ValueError as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)


@router.post("/character/{character_id}/retainer/{retainer_id}/equip")
async def retainer_equip(request: Request, character_id: str, retainer_id: str,
                         category: str = Form("item"), instance_id: str = Form(...),
                         slot: str | None = Form(None)):
    spec = _load_spec_or_404(request, character_id)
    data = request.app.state.game_data
    ret = next((r for r in spec.retainers if r.id == retainer_id), None)
    if ret is None:
        raise HTTPException(404, "No such retainer")
    owner = _SL(kind="retainer", id=retainer_id)
    try:
        _ia.equip_thing(spec, category, instance_id, data=data, owner=owner, slot=slot,
                        two_weapon=ret.spec.ruleset.two_weapon_fighting)
    except (ValueError, WieldError) as e:
        raise HTTPException(400, str(e))
    save_character(character_id, spec, request.state.characters_dir)
    return RedirectResponse(f"/character/{character_id}", status_code=303)
