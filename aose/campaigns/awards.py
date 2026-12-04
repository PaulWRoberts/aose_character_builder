"""Atomic referee play actions, persisted previews, and private receipts.

Only this service translates campaign authority into character mutations. The
engine remains unaware of accounts and persistence. Full character snapshots
are private database records used for optimistic concurrency and exact undo;
they are never returned by the public methods.
"""
from __future__ import annotations

import json
import time
import uuid

from aose.campaigns.content import validate_campaign_acquisitions
from aose.campaigns.repository import ensure_schema, read_snapshot
from aose.campaigns.service import CampaignError, require_active, require_campaign
from aose.engine import encumbrance, enchant, hp, leveling, magic, possessions, shop
from aose.engine import identify as _identify
from aose.engine import spell_sources, storage, valuables
from aose.engine.currency import DENOMINATIONS
from aose.engine.sources import content_enabled
from aose.models import Ammunition, CharacterSpec, Container, MagicItem, RuleSet
from aose.models.storage import StorageLocation


PREVIEW_SECONDS = 30 * 60
MAX_AMOUNT = 2**31 - 1
MAX_QUANTITY = 1000
MAX_RECIPIENTS = 1000
MAX_GRANTS = 100
CARRIED = StorageLocation(kind="carried")


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _integer(value, label, minimum=0, maximum=MAX_AMOUNT):
    if type(value) is not int or not minimum <= value <= maximum:
        raise CampaignError(400, f"{label} must be an integer from {minimum} to {maximum}.")
    return value


def _text(value, label, maximum=2000, required=False):
    if not isinstance(value, str) or len(value) > maximum:
        raise CampaignError(400, f"{label} must be text of at most {maximum} characters.")
    value = value.strip()
    if required and not value:
        raise CampaignError(400, f"{label} is required.")
    return value


class AwardsService:
    def __init__(self, database, data):
        self.database = database
        self.data = data
        ensure_schema(database)

    def _referee(self, conn, campaign_id, uid):
        campaign = require_campaign(conn, campaign_id, uid, referee=True)
        require_active(campaign)
        return campaign

    def _assignment(self, conn, campaign_id, assignment_id, status=404):
        row = conn.execute(
            """SELECT a.id AS assignment_id,a.grandfathered_items,c.* FROM assignments a
               JOIN characters c ON c.id=a.character_id
               JOIN members m ON m.campaign_id=a.campaign_id AND m.uid=c.owner_uid
               WHERE a.id=? AND a.campaign_id=?""", (assignment_id, campaign_id),
        ).fetchone()
        if row is None:
            raise CampaignError(status, "Character assignment is no longer available.")
        return row

    def _existing(self, conn, operation_id, campaign_id, uid, kind):
        existing = conn.execute("SELECT * FROM operations WHERE id=?", (operation_id,)).fetchone()
        if existing is None:
            return None
        if (existing["campaign_id"], existing["actor_uid"], existing["kind"]) != (campaign_id, uid, kind):
            raise CampaignError(409, "This operation ID has already been used.")
        return self._receipt(conn, existing, uid)

    def _recipient(self, row, before, after, allocation):
        return {
            "assignment_id": row["assignment_id"], "character_id": row["id"],
            "owner_uid": row["owner_uid"], "name": before.name,
            "revision": row["revision"], "before_spec": before.model_dump(mode="json"),
            "after_spec": after.model_dump(mode="json"),
            "allocation": allocation,
            "details": self._details(before, after, allocation),
        }

    def _details(self, before, after, allocation=None):
        allocation = allocation or {}
        xp = [{"class_id": old.class_id, "name": self.data.classes[old.class_id].name,
               "before": old.xp, "after": new.xp, "delta": new.xp - old.xp}
              for old, new in zip(before.classes, after.classes)]
        coins_before = {d: sum(c.count for c in before.coins if c.denom == d and c.location == CARRIED)
                        for d in DENOMINATIONS}
        coins_after = {d: sum(c.count for c in after.coins if c.denom == d and c.location == CARRIED)
                       for d in DENOMINATIONS}
        items = []
        for collection in ("items", "containers", "magic_items", "spell_sources", "gems", "jewellery"):
            old = {i.instance_id: i for i in getattr(before, collection)}
            new = {i.instance_id: i for i in getattr(after, collection)}
            for instance_id in dict.fromkeys([*old, *new]):
                a, b = old.get(instance_id), new.get(instance_id)
                if a == b:
                    continue
                item = b if b is not None else a
                old_count, new_count = (getattr(a, "count", 1) if a else 0), (getattr(b, "count", 1) if b else 0)
                catalog_id = getattr(item, "catalog_id", None)
                catalog = self.data.items.get(catalog_id)
                kind = {"items": "item", "containers": "container", "magic_items": "magic_item",
                        "spell_sources": "spell_source", "gems": "gem", "jewellery": "jewellery"}[collection]
                name = catalog.name if catalog else getattr(item, "name", "")
                if collection == "items" and item.enchantment_id:
                    kind = "enchanted"
                    resolved = enchant.resolve_instance(item, self.data)
                    name = resolved.name if resolved else catalog_id
                elif collection == "spell_sources":
                    name = item.name or ("Spell book" if item.kind == "spellbook" else "Scroll")
                elif collection in ("gems", "jewellery"):
                    name = item.label or ("Gem" if collection == "gems" else "Jewellery")
                entry = {"kind": kind, "name": name, "instance_id": instance_id,
                         "before_count": old_count, "after_count": new_count,
                         "delta": new_count - old_count}
                for key in ("catalog_id", "enchantment_id", "charges_max", "charges_remaining", "value", "damaged"):
                    if hasattr(item, key):
                        entry[key] = getattr(item, key)
                if hasattr(item, "extra_modifiers"):
                    entry["extra_modifiers"] = [m.model_dump(mode="json") for m in item.extra_modifiers]
                if collection == "spell_sources":
                    entry["spell_ids"] = [e.spell_id for e in item.entries]
                if _identify.is_unidentified(item):
                    entry["unidentified"] = True
                    entry["disguise"] = _identify.disguised_name(item, self.data)
                items.append(entry)
        if before.other_possessions != after.other_possessions:
            # Preserve repeated possessions; these strings have no object IDs.
            from collections import Counter
            old, new = Counter(before.other_possessions), Counter(after.other_possessions)
            for name in dict.fromkeys([*old, *new]):
                if old[name] != new[name]:
                    items.append({"kind": "possession", "name": name, "instance_id": "",
                                  "before_count": old[name], "after_count": new[name],
                                  "delta": new[name] - old[name]})
        weight_before = encumbrance.carried_weight_cn(before, self.data)
        weight_after = encumbrance.carried_weight_cn(after, self.data)
        hp_before, hp_after = hp.current_hp(before, self.data), hp.current_hp(after, self.data)
        return {
            "base_xp": allocation.get("xp", 0), "xp": xp,
            "coins": {d: coins_after[d] - coins_before[d] for d in DENOMINATIONS
                      if coins_after[d] != coins_before[d]},
            "coin_values": {d: {"before": coins_before[d], "after": coins_after[d]}
                            for d in DENOMINATIONS if coins_after[d] != coins_before[d]},
            "items": items, "grants": self._grant_summaries(allocation.get("grants", [])),
            "hp": {"before": hp_before, "after": hp_after, "delta": hp_after - hp_before},
            "encumbrance": {"before": weight_before, "after": weight_after,
                            "delta": weight_after - weight_before,
                            "movement_before": encumbrance.effective_movement(before, self.data),
                            "movement_after": encumbrance.effective_movement(after, self.data)},
        }

    def _grant_summaries(self, grants):
        result = []
        for grant in grants:
            quantity = grant.get("quantity", grant.get("count", 1))
            catalog = self.data.items.get(grant.get("catalog_id", grant.get("base_id")))
            bundle = getattr(catalog, "bundle_count", 1)
            result.append({"kind": grant["kind"], "quantity": quantity,
                           "bundles": grant.get("bundles", False), "bundle_count": bundle,
                           "units": quantity * bundle if grant.get("bundles", False) else quantity})
        return result

    def _catalog(self, spec, catalog_id, category=None):
        item = self.data.items.get(catalog_id)
        if item is None:
            raise CampaignError(400, f"Unknown item {catalog_id!r}.")
        if item.item_type in ("animal", "vehicle", "animal_armor"):
            raise CampaignError(400, "Animals and vehicles cannot be awarded.")
        category = category or ("magic_items" if item.magic or isinstance(item, MagicItem) else "equipment")
        if not any(content_enabled(source_id, category, spec.ruleset)
                   for source_id in [item.source, *item.additional_sources]):
            raise CampaignError(400, f"{item.name} is disabled by this character's content rules.")
        return item

    def _validate_grant(self, spec, grant):
        if not isinstance(grant, dict):
            raise CampaignError(400, "Each grant must be an object.")
        kind = grant.get("kind")
        _integer(grant.get("quantity", grant.get("count", 1)), "Grant quantity", 1, MAX_QUANTITY)
        if type(grant.get("bundles", False)) is not bool:
            raise CampaignError(400, "Bundles must be true or false.")
        if kind in ("item", "magic_item", "enchanted"):
            if type(grant.get("identified", False)) is not bool:
                raise CampaignError(400, "Identified must be true or false.")
            _text(grant.get("appearance", ""), "Appearance", 200)
        if kind in ("item", "container", "magic_item"):
            catalog_id = _text(grant.get("catalog_id", ""), "Catalog item", 200, True)
            item = self._catalog(spec, catalog_id)
            if kind == "container" and not isinstance(item, Container):
                raise CampaignError(400, "The selected item is not a container.")
            if kind == "magic_item" and not isinstance(item, MagicItem):
                raise CampaignError(400, "The selected item is not a magic item.")
        elif kind == "enchanted":
            base_id = _text(grant.get("base_id", ""), "Base item", 200, True)
            item = self._catalog(spec, base_id)
            ench = self.data.enchantments.get(grant.get("enchantment_id"))
            if ench is None or not enchant.is_compatible(item, ench):
                raise CampaignError(400, "Choose a compatible item and enchantment.")
            if not content_enabled(ench.source, "magic_items", spec.ruleset):
                raise CampaignError(400, "This enchantment is disabled by this character's content rules.")
        elif kind == "spell_source":
            source_kind = grant.get("source_kind", "scroll")
            caster_type = "arcane" if source_kind == "spellbook" else grant.get("caster_type", "arcane")
            if source_kind not in ("scroll", "spellbook") or caster_type not in ("arcane", "divine"):
                raise CampaignError(400, "Choose a valid spell document and caster type.")
            ids = grant.get("spell_ids", [])
            if not isinstance(ids, list) or not 1 <= len(ids) <= 1000 or any(not isinstance(s, str) for s in ids):
                raise CampaignError(400, "A spell document needs a list of spells.")
            list_id = grant.get("list_id") if source_kind == "spellbook" else None
            for sid in ids:
                spell = self.data.spells.get(sid)
                if spell is None:
                    raise CampaignError(400, f"Unknown spell {sid!r}.")
                if spell.level == 0 and not spec.ruleset.cantrips:
                    raise CampaignError(400, "Cantrips are disabled for this character.")
                enabled_lists = {lid for lid in spell.spell_lists if lid in self.data.spell_lists
                                 and self.data.spell_lists[lid].caster_type == caster_type
                                 and content_enabled(self.data.spell_lists[lid].source, "classes", spec.ruleset)}
                if not enabled_lists or (list_id and list_id not in enabled_lists):
                    raise CampaignError(400, f"{spell.name} is unavailable under this character's spell content rules.")
            for key in ("name", "language"):
                if key in grant:
                    _text(grant[key], key.title(), 200)
        elif kind in ("gem", "jewellery"):
            _integer(grant.get("value"), "Value", 1)
            _text(grant.get("label", ""), "Label", 200)
            if kind == "jewellery" and type(grant.get("damaged", False)) is not bool:
                raise CampaignError(400, "Damaged must be true or false.")
        elif kind == "possession":
            _text(grant.get("text", ""), "Possession", 2000, True)
        else:
            raise CampaignError(400, "Unknown grant kind.")

    def _apply_grant(self, spec, grant):
        self._validate_grant(spec, grant)
        kind = grant["kind"]
        quantity = grant.get("quantity", grant.get("count", 1))
        # Referee-awarded magic arrives unidentified unless the grant says not.
        hidden = {"identified": bool(grant.get("identified", False)),
                  "appearance": grant.get("appearance", "").strip()}
        if kind == "gem":
            spec.gems = valuables.add_gem(spec.gems, grant["value"], quantity, grant.get("label", ""))
            return
        if kind in ("item", "magic_item"):
            item = self.data.items[grant["catalog_id"]]
            if not isinstance(item, Container) and not magic.needs_instance(item):
                count = quantity * getattr(item, "bundle_count", 1) if grant.get("bundles", False) else quantity
                storage.add_item(spec, item.id, count, CARRIED, self.data,
                                 **(hidden if _identify.is_identifiable_catalog(item) else {}))
                return
        if kind == "enchanted" and isinstance(self.data.items[grant["base_id"]], Ammunition):
            instance = enchant.new_enchanted_instance(grant["base_id"], grant["enchantment_id"], self.data)
            instance.identified, instance.appearance = hidden["identified"], hidden["appearance"]
            instance.count = quantity * self.data.items[grant["base_id"]].bundle_count if grant.get("bundles", False) else quantity
            spec.items.append(instance)
            return
        for _ in range(quantity):
            if kind in ("item", "container", "magic_item"):
                item = self.data.items[grant["catalog_id"]]
                if magic.needs_instance(item):
                    instance = magic.new_magic_instance(item.id, self.data)
                    instance.identified, instance.appearance = hidden["identified"], hidden["appearance"]
                    spec.magic_items = [*spec.magic_items, instance]
                else:
                    shop.add_free_item(spec, item.id, self.data)
            elif kind == "enchanted":
                instance = enchant.new_enchanted_instance(grant["base_id"], grant["enchantment_id"], self.data)
                instance.identified, instance.appearance = hidden["identified"], hidden["appearance"]
                spec.items.append(instance)
            elif kind == "spell_source":
                source_kind = grant.get("source_kind", "scroll")
                spec.spell_sources = spell_sources.add_spell_source(
                    spec.spell_sources, source_kind, grant.get("caster_type", "arcane"), grant["spell_ids"], self.data,
                    name=grant.get("name", ""), list_id=grant.get("list_id") if source_kind == "spellbook" else None,
                    language=grant.get("language", "Common"))
            elif kind == "jewellery":
                spec.jewellery = valuables.add_jewellery(spec.jewellery, grant["value"],
                                                       grant.get("damaged", False), grant.get("label", ""))
            elif kind == "possession":
                spec.other_possessions = possessions.add_possession(spec.other_possessions, grant["text"])

    def _validate_allocation(self, allocation):
        if not isinstance(allocation, dict):
            raise CampaignError(400, "Each recipient allocation must be an object.")
        assignment_id = _text(allocation.get("assignment_id", ""), "Recipient", 200, True)
        xp = _integer(allocation.get("xp", 0), "Base XP")
        coins = allocation.get("coins", {})
        if not isinstance(coins, dict) or any(d not in DENOMINATIONS for d in coins):
            raise CampaignError(400, "Choose valid coin denominations.")
        coins = {d: _integer(n, d.upper()) for d, n in coins.items()}
        grants = allocation.get("grants", [])
        if not isinstance(grants, list) or len(grants) > MAX_GRANTS:
            raise CampaignError(400, f"Choose at most {MAX_GRANTS} grants per recipient.")
        # Copy caller-owned data: modifying it after preview cannot change its
        # resolved payload, and only JSON-shaped inputs reach persistence.
        try:
            grants = json.loads(_json(grants))
        except (TypeError, ValueError):
            raise CampaignError(400, "Grants must contain valid JSON values.") from None
        return {"assignment_id": assignment_id, "xp": xp, "coins": coins, "grants": grants}

    def preview(self, campaign_id, uid, allocations, session_label="", reason=""):
        with self.database.transaction() as conn:
            campaign = self._referee(conn, campaign_id, uid)
            canonical_rules = RuleSet.model_validate_json(campaign["ruleset"])
            session_label = _text(session_label, "Session label", 200)
            reason = _text(reason, "Reason")
            if not isinstance(allocations, list) or not 1 <= len(allocations) <= MAX_RECIPIENTS:
                raise CampaignError(400, "Choose at least one recipient.")
            allocations = [self._validate_allocation(a) for a in allocations]
            ids = [a["assignment_id"] for a in allocations]
            if len(ids) != len(set(ids)):
                raise CampaignError(400, "A recipient may appear only once.")
            recipients = []
            for allocation in allocations:
                row = self._assignment(conn, campaign_id, allocation["assignment_id"])
                before = CharacterSpec.model_validate_json(row["spec"])
                after = before.model_copy(deep=True)
                try:
                    leveling.grant_xp(after, self.data, allocation["xp"])
                    for denom, amount in allocation["coins"].items():
                        if amount:
                            storage.add_coins(after, denom, amount, CARRIED)
                    for grant in allocation["grants"]:
                        self._apply_grant(after, grant)
                    validate_campaign_acquisitions(
                        before, after, before.ruleset, self.data,
                        canonical_rules=canonical_rules,
                        grandfathered_items=json.loads(row["grandfathered_items"]))
                    recipients.append(self._recipient(row, before, after, allocation))
                except (CampaignError, ValueError, KeyError, TypeError) as error:
                    message = error.message if isinstance(error, CampaignError) else str(error)
                    raise CampaignError(400, f"{before.name}: {message}") from error
            operation_id = uuid.uuid4().hex
            expires_at = int(time.time()) + PREVIEW_SECONDS
            actor = conn.execute("SELECT display_name FROM members WHERE campaign_id=? AND uid=?", (campaign_id, uid)).fetchone()
            payload = {"session_label": session_label, "reason": reason, "actor": actor["display_name"],
                       "recipients": recipients}
            conn.execute("""INSERT INTO award_previews(id,campaign_id,actor_uid,campaign_revision,expires_at,payload)
                            VALUES (?,?,?,?,?,?)""", (operation_id, campaign_id, uid, campaign["revision"], expires_at, _json(payload)))
            return self._public_preview(operation_id, campaign_id, expires_at, payload)

    @staticmethod
    def _public_recipient(recipient):
        return {k: recipient[k] for k in ("assignment_id", "character_id", "name", "revision", "details") if k in recipient}

    def _public_preview(self, operation_id, campaign_id, expires_at, payload):
        return {"id": operation_id, "operation_id": operation_id, "campaign_id": campaign_id,
                "expires_at": expires_at, "session_label": payload["session_label"], "reason": payload["reason"],
                "actor": payload["actor"], "recipients": [self._public_recipient(r) for r in payload["recipients"]]}

    def _preview_row(self, conn, campaign, uid, operation_id):
        row = conn.execute("SELECT * FROM award_previews WHERE id=? AND campaign_id=? AND actor_uid=?",
                           (operation_id, campaign["id"], uid)).fetchone()
        if row is None:
            raise CampaignError(409, "This preview is no longer available; prepare a new award.")
        if row["expires_at"] <= time.time() or row["campaign_revision"] != campaign["revision"]:
            raise CampaignError(409, "This preview has expired or campaign membership changed; prepare a new award.")
        return row

    def get_preview(self, campaign_id, uid, operation_id):
        with read_snapshot(self.database) as conn:
            campaign = self._referee(conn, campaign_id, uid)
            row = self._preview_row(conn, campaign, uid, operation_id)
            return self._public_preview(row["id"], campaign_id, row["expires_at"], json.loads(row["payload"]))

    def _write_operation(self, conn, operation_id, campaign_id, uid, kind, payload, reverses_id=None):
        conn.execute("""INSERT INTO operations(id,campaign_id,actor_uid,kind,created_at,session_label,reason,payload,reverses_id)
                        VALUES (?,?,?,?,?,?,?,?,?)""", (operation_id, campaign_id, uid, kind, int(time.time()),
                        payload.get("session_label", ""), payload.get("reason", ""), _json(payload), reverses_id))
        for recipient in payload["recipients"]:
            before = CharacterSpec.model_validate(recipient["before_spec"])
            after = CharacterSpec.model_validate(recipient["after_spec"])
            changed = conn.execute("UPDATE characters SET spec=?,revision=revision+1 WHERE id=? AND revision=?",
                                   (after.model_dump_json(), recipient["character_id"], recipient["revision"]))
            if changed.rowcount != 1:
                raise CampaignError(409, "A recipient changed; prepare a new action.")
            conn.execute("""INSERT INTO operation_recipients(operation_id,character_id,owner_uid,name,before_spec,after_spec,post_revision,details)
                            VALUES (?,?,?,?,?,?,?,?)""", (operation_id, recipient["character_id"], recipient["owner_uid"], recipient["name"],
                            before.model_dump_json(), after.model_dump_json(), recipient["revision"] + 1, _json(recipient["details"])))
        return self._receipt(conn, conn.execute("SELECT * FROM operations WHERE id=?", (operation_id,)).fetchone(), uid)

    def confirm(self, campaign_id, uid, operation_id):
        with self.database.transaction() as conn:
            campaign = self._referee(conn, campaign_id, uid)
            existing = self._existing(conn, operation_id, campaign_id, uid, "award")
            if existing is not None:
                return existing
            row = self._preview_row(conn, campaign, uid, operation_id)
            payload = json.loads(row["payload"])
            canonical_rules = RuleSet.model_validate_json(campaign["ruleset"])
            for recipient in payload["recipients"]:
                current = self._assignment(conn, campaign_id, recipient["assignment_id"], status=409)
                if current["id"] != recipient["character_id"] or current["revision"] != recipient["revision"]:
                    raise CampaignError(409, "A recipient changed; prepare a new award.")
                spec = CharacterSpec.model_validate_json(current["spec"])
                if spec.model_dump(mode="json") != recipient["before_spec"]:
                    raise CampaignError(409, "A recipient changed; prepare a new award.")
                try:
                    for grant in recipient["allocation"]["grants"]:
                        self._validate_grant(spec, grant)
                    validate_campaign_acquisitions(
                        spec, CharacterSpec.model_validate(recipient["after_spec"]), spec.ruleset, self.data,
                        canonical_rules=canonical_rules,
                        grandfathered_items=json.loads(current["grandfathered_items"]))
                except (CampaignError, ValueError, KeyError, TypeError) as error:
                    raise CampaignError(409, "Recipient content eligibility changed; prepare a new award.") from error
            result = self._write_operation(conn, operation_id, campaign_id, uid, "award", payload)
            conn.execute("DELETE FROM award_previews WHERE id=?", (operation_id,))
            return result

    def health(self, campaign_id, uid, assignment_id, action, amount, revision, operation_id, reason=""):
        with self.database.transaction() as conn:
            self._referee(conn, campaign_id, uid)
            operation_id = _text(operation_id, "Operation ID", 200, True)
            existing = self._existing(conn, operation_id, campaign_id, uid, "health")
            if existing is not None:
                return existing
            if conn.execute("SELECT 1 FROM award_previews WHERE id=?", (operation_id,)).fetchone():
                raise CampaignError(409, "This operation ID is already used by an award preview.")
            _integer(amount, "Health amount")
            _integer(revision, "Character revision", 1)
            reason = _text(reason, "Reason")
            if action not in ("damage", "heal", "set"):
                raise CampaignError(400, "Choose damage, heal, or set HP.")
            row = self._assignment(conn, campaign_id, assignment_id)
            if row["revision"] != revision:
                raise CampaignError(409, "This character changed; refresh before changing HP.")
            before = CharacterSpec.model_validate_json(row["spec"])
            after = before.model_copy(deep=True)
            after.damage_taken = {"damage": hp.apply_damage, "heal": hp.apply_healing, "set": hp.set_current_hp}[action](after, self.data, amount)
            actor = conn.execute("SELECT display_name FROM members WHERE campaign_id=? AND uid=?", (campaign_id, uid)).fetchone()
            payload = {"actor": actor["display_name"], "reason": reason, "session_label": "", "action": action,
                       "amount": amount, "recipients": [self._recipient(row, before, after, {})]}
            return self._write_operation(conn, operation_id, campaign_id, uid, "health", payload)

    def _receipt(self, conn, operation, uid, own_only=False):
        campaign = conn.execute("SELECT * FROM campaigns WHERE id=?", (operation["campaign_id"],)).fetchone()
        member = conn.execute("SELECT 1 FROM members WHERE campaign_id=? AND uid=?", (operation["campaign_id"], uid)).fetchone()
        referee = not own_only and member is not None and campaign["referee_uid"] == uid
        query = "SELECT * FROM operation_recipients WHERE operation_id=?"
        parameters = [operation["id"]]
        if not referee:
            query += " AND owner_uid=?"
            parameters.append(uid)
        rows = conn.execute(query + " ORDER BY rowid", parameters).fetchall()
        if not rows:
            raise CampaignError(404, "Receipt not found.")
        payload = json.loads(operation["payload"])
        result = {"id": operation["id"], "operation_id": operation["id"], "campaign_id": operation["campaign_id"],
                  "kind": operation["kind"], "created_at": operation["created_at"], "session_label": operation["session_label"],
                  "reason": operation["reason"], "actor": payload.get("actor", "Referee"), "reverses_id": operation["reverses_id"],
                  "recipients": []}
        recipient_metadata = {r["character_id"]: r for r in payload["recipients"]}
        for row in rows:
            metadata = recipient_metadata[row["character_id"]]
            details = json.loads(row["details"])
            if not referee:
                details = self._disguise_details(details)
            result["recipients"].append({"assignment_id": metadata["assignment_id"], "character_id": row["character_id"],
                                         "name": row["name"], "revision": row["post_revision"], "post_revision": row["post_revision"],
                                         "details": details})
        return result

    @staticmethod
    def _disguise_details(details):
        """Players see unidentified items only by their disguised name."""
        for entry in details.get("items", []):
            if entry.get("unidentified"):
                entry["name"] = entry.get("disguise", "Unidentified magic item")
                for key in ("catalog_id", "enchantment_id", "charges_max", "charges_remaining", "extra_modifiers"):
                    entry.pop(key, None)
        return details

    def unidentified(self, campaign_id, uid, assignment_id):
        """Referee-only: the assignment's unidentified items with true names."""
        with read_snapshot(self.database) as conn:
            self._referee(conn, campaign_id, uid)
            row = self._assignment(conn, campaign_id, assignment_id)
            return _identify.unidentified_entries(CharacterSpec.model_validate_json(row["spec"]), self.data)

    def identify(self, campaign_id, uid, assignment_id, instance_id, revision, operation_id, reason=""):
        with self.database.transaction() as conn:
            self._referee(conn, campaign_id, uid)
            operation_id = _text(operation_id, "Operation ID", 200, True)
            existing = self._existing(conn, operation_id, campaign_id, uid, "identify")
            if existing is not None:
                return existing
            if conn.execute("SELECT 1 FROM award_previews WHERE id=?", (operation_id,)).fetchone():
                raise CampaignError(409, "This operation ID is already used by an award preview.")
            _integer(revision, "Character revision", 1)
            instance_id = _text(instance_id, "Item", 200, True)
            reason = _text(reason, "Reason")
            row = self._assignment(conn, campaign_id, assignment_id)
            if row["revision"] != revision:
                raise CampaignError(409, "This character changed; refresh before identifying.")
            before = CharacterSpec.model_validate_json(row["spec"])
            after = before.model_copy(deep=True)
            entry = next((e for e in _identify.unidentified_entries(before, self.data)
                          if e["instance_id"] == instance_id), None)
            try:
                _identify.identify(after, instance_id, self.data)
            except ValueError as error:
                raise CampaignError(400, str(error)) from error
            recipient = self._recipient(row, before, after, {})
            items = recipient["details"]["items"]
            if entry is not None and not any(i["instance_id"] == instance_id for i in items):
                # _details diffs only the PC's own collections; a retainer's
                # item still needs its line on the receipt.
                items.append({"kind": "identified", "name": entry["name"], "instance_id": instance_id,
                              "before_count": entry["count"], "after_count": entry["count"], "delta": 0})
            actor = conn.execute("SELECT display_name FROM members WHERE campaign_id=? AND uid=?", (campaign_id, uid)).fetchone()
            payload = {"actor": actor["display_name"], "reason": reason, "session_label": "",
                       "recipients": [recipient]}
            return self._write_operation(conn, operation_id, campaign_id, uid, "identify", payload)

    def receipt(self, operation_id, uid):
        with read_snapshot(self.database) as conn:
            row = conn.execute("SELECT * FROM operations WHERE id=?", (operation_id,)).fetchone()
            if row is None:
                raise CampaignError(404, "Receipt not found.")
            return self._receipt(conn, row, uid)

    def history(self, campaign_id, uid):
        with read_snapshot(self.database) as conn:
            campaign = require_campaign(conn, campaign_id, uid)
            query = "SELECT o.* FROM operations o WHERE o.campaign_id=?"
            parameters = [campaign_id]
            if campaign["referee_uid"] != uid:
                query += " AND EXISTS(SELECT 1 FROM operation_recipients r WHERE r.operation_id=o.id AND r.owner_uid=?)"
                parameters.append(uid)
            rows = conn.execute(query + " ORDER BY o.created_at DESC,o.rowid DESC", parameters).fetchall()
            return [self._receipt(conn, row, uid) for row in rows]

    def personal_history(self, uid):
        with read_snapshot(self.database) as conn:
            rows = conn.execute("""SELECT o.* FROM operations o WHERE EXISTS(
                SELECT 1 FROM operation_recipients r WHERE r.operation_id=o.id AND r.owner_uid=?)
                ORDER BY o.created_at DESC,o.rowid DESC""", (uid,)).fetchall()
            return [self._receipt(conn, row, uid, own_only=True) for row in rows]

    def reverse(self, campaign_id, uid, operation_id, reversal_id):
        with self.database.transaction() as conn:
            self._referee(conn, campaign_id, uid)
            reversal_id = _text(reversal_id, "Reversal ID", 200, True)
            existing = self._existing(conn, reversal_id, campaign_id, uid, "reversal")
            if existing is not None:
                if existing["reverses_id"] != operation_id:
                    raise CampaignError(409, "This reversal ID has already been used.")
                return existing
            if conn.execute("SELECT 1 FROM award_previews WHERE id=?", (reversal_id,)).fetchone():
                raise CampaignError(409, "This operation ID is already used by an award preview.")
            operation = conn.execute("SELECT * FROM operations WHERE id=? AND campaign_id=?", (operation_id, campaign_id)).fetchone()
            if operation is None:
                raise CampaignError(404, "Award not found.")
            if operation["kind"] != "award":
                raise CampaignError(409, "Only awards can be reversed.")
            if conn.execute("SELECT 1 FROM operations WHERE reverses_id=?", (operation_id,)).fetchone():
                raise CampaignError(409, "This award has already been reversed.")
            original = json.loads(operation["payload"])
            records = conn.execute("SELECT * FROM operation_recipients WHERE operation_id=? ORDER BY rowid", (operation_id,)).fetchall()
            metadata = {r["character_id"]: r for r in original["recipients"]}
            recipients = []
            for record in records:
                source = metadata[record["character_id"]]
                current = self._assignment(conn, campaign_id, source["assignment_id"], status=409)
                if current["id"] != record["character_id"] or current["revision"] != record["post_revision"]:
                    raise CampaignError(409, "A recipient changed after this award; automatic reversal is unavailable.")
                before = CharacterSpec.model_validate_json(current["spec"])
                if before != CharacterSpec.model_validate_json(record["after_spec"]):
                    raise CampaignError(409, "A recipient changed after this award; automatic reversal is unavailable.")
                after = CharacterSpec.model_validate_json(record["before_spec"])
                recipients.append(self._recipient(current, before, after, {}))
            actor = conn.execute("SELECT display_name FROM members WHERE campaign_id=? AND uid=?", (campaign_id, uid)).fetchone()
            payload = {"actor": actor["display_name"], "session_label": operation["session_label"],
                       "reason": "Reversal of award " + operation_id, "recipients": recipients}
            return self._write_operation(conn, reversal_id, campaign_id, uid, "reversal", payload, reverses_id=operation_id)
