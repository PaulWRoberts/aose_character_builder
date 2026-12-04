"""Transactional membership and lifecycle for hosted campaigns."""
import hashlib
import json
import secrets
import sqlite3
import time
from uuid import uuid4

from aose.models import CharacterSpec, RuleSet

from .projection import campaign_spec
from .repository import ensure_schema, read_snapshot


CAMPAIGN_NAME_MAX = 80
INVITATION_LIFETIME = 7 * 24 * 60 * 60
NOMINATION_LIFETIME = 7 * 24 * 60 * 60


class CampaignError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.status_code = status
        self.message = message


def require_campaign(conn, campaign_id, uid, referee=False):
    """Resolve current authority; unrelated identities never discover a row."""
    campaign = conn.execute(
        "SELECT c.* FROM campaigns c JOIN members m ON m.campaign_id=c.id "
        "WHERE c.id=? AND m.uid=?", (campaign_id, uid),
    ).fetchone()
    if campaign is None:
        raise CampaignError(404, 'Campaign not found.')
    if referee and campaign['referee_uid'] != uid:
        raise CampaignError(403, 'Only the current referee can perform this action.')
    return campaign


def require_active(campaign):
    if campaign['status'] != 'active':
        raise CampaignError(409, 'This campaign is archived.')
    return campaign


def campaign_identity(conn, character_id, viewer_uid):
    """Sheet-header identity for a character assigned to an *active* campaign."""
    row = conn.execute(
        'SELECT c.id,c.name,c.referee_uid FROM assignments a JOIN campaigns c ON c.id=a.campaign_id '
        "WHERE a.character_id=? AND c.status='active'", (character_id,),
    ).fetchone()
    if row is None:
        return None
    return {'campaign_id': row['id'], 'campaign': row['name'],
            'is_referee': viewer_uid is not None and viewer_uid == row['referee_uid']}


def _text(value, label, maximum):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise CampaignError(400, f'{label} must contain between 1 and {maximum} characters.')
    return value.strip()


def _username(database, uid):
    """Members appear under their site-wide username (a denormalized copy)."""
    from aose.web.auth.usernames import username_for
    username = username_for(database, uid)
    if username is None:
        raise CampaignError(403, 'Choose a username first.')
    return username


def _campaign(row, uid):
    return {key: row[key] for key in ('id', 'name', 'status', 'revision')} | {
        'is_referee': row['referee_uid'] == uid,
        'ruleset': RuleSet.model_validate_json(row['ruleset']).model_dump(mode='json'),
        'rules_revision': row['rules_revision'],
    }


def _ruleset(value):
    try:
        return RuleSet() if value is None else RuleSet.model_validate(value).model_copy(deep=True)
    except ValueError as exc:
        raise CampaignError(400, 'Invalid campaign rules.') from exc


def _bump(conn, campaign_id):
    conn.execute('UPDATE campaigns SET revision=revision+1 WHERE id=?', (campaign_id,))


def _invalidate(conn, campaign_id):
    conn.execute('UPDATE invitations SET revoked=1 WHERE campaign_id=?', (campaign_id,))
    conn.execute('DELETE FROM award_previews WHERE campaign_id=?', (campaign_id,))
    conn.execute("UPDATE join_requests SET status='cancelled' WHERE campaign_id=? AND status='pending'", (campaign_id,))
    conn.execute("UPDATE nominations SET status='cancelled' WHERE campaign_id=? AND status='pending'", (campaign_id,))


def _assignment(conn, campaign_id, assignment_id):
    row = conn.execute(
        'SELECT a.*, ch.owner_uid, ch.spec, ch.revision '
        'FROM assignments a JOIN characters ch ON ch.id=a.character_id '
        'WHERE a.id=? AND a.campaign_id=?', (assignment_id, campaign_id),
    ).fetchone()
    if row is None:
        raise CampaignError(404, 'Character assignment not found.')
    return row


def _invitation(conn, token):
    if not isinstance(token, str) or not token or len(token) > 256:
        raise CampaignError(404, 'Invitation not found or expired.')
    row = conn.execute(
        'SELECT i.*, c.name, c.status FROM invitations i '
        'JOIN campaigns c ON c.id=i.campaign_id WHERE i.token_hash=?',
        (hashlib.sha256(token.encode()).hexdigest(),),
    ).fetchone()
    if row is None or row['revoked'] or row['expires_at'] <= time.time() or row['status'] != 'active':
        raise CampaignError(404, 'Invitation not found or expired.')
    return row


class CampaignService:
    def __init__(self, database, data=None):
        self.database = database
        self.data = data
        ensure_schema(database)

    def create(self, uid, name, ruleset=None):
        name = _text(name, 'Campaign name', CAMPAIGN_NAME_MAX)
        display_name = _username(self.database, uid)
        rules = _ruleset(ruleset)
        identity = uuid4().hex
        with self.database.transaction() as conn:
            conn.execute("INSERT INTO campaigns(id,name,referee_uid,status,revision,ruleset,rules_revision) "
                         "VALUES(?,?,?,'active',1,?,1)", (identity, name, uid, rules.model_dump_json()))
            conn.execute('INSERT INTO members(campaign_id,uid,display_name,id) VALUES(?,?,?,?)',
                         (identity, uid, display_name, uuid4().hex))
            return _campaign(require_campaign(conn, identity, uid), uid)

    def update_rules(self, campaign_id, uid, ruleset, expected_revision=None, data=None):
        """Apply GM policy atomically, preserving existing selections via policy."""
        with self.database.transaction() as conn:
            campaign = require_active(require_campaign(conn, campaign_id, uid, referee=True))
            rules = _ruleset(ruleset)
            if expected_revision is not None and expected_revision != campaign['rules_revision']:
                raise CampaignError(409, 'Campaign rules changed. Refresh the rules before saving.')
            if rules == RuleSet.model_validate_json(campaign['ruleset']):
                return _campaign(campaign, uid)
            characters = conn.execute(
                'SELECT ch.id,ch.spec,a.id AS assignment_id,a.grandfathered_items FROM assignments a '
                'JOIN characters ch ON ch.id=a.character_id WHERE a.campaign_id=?', (campaign_id,),
            ).fetchall()
            game_data = data if data is not None else self.data
            if characters and game_data is None:
                raise CampaignError(400, 'Game data is required to update existing campaign characters.')
            if characters:
                from .policy import derive_effective_rules, grandfather_equipment_ids
                base = rules.model_dump(mode='json')
                old_campaign_rules = RuleSet.model_validate_json(campaign['ruleset'])
                for row in characters:
                    spec = CharacterSpec.model_validate_json(row['spec'])
                    effective = derive_effective_rules(spec, spec.ruleset, rules, game_data)
                    equipment_ids = grandfather_equipment_ids(spec, old_campaign_rules, rules,
                        json.loads(row['grandfathered_items']), game_data)
                    overrides = {key: value for key, value in effective.model_dump(mode='json').items()
                                 if value != base[key]}
                    spec.ruleset = effective
                    conn.execute('UPDATE characters SET spec=?,revision=revision+1 WHERE id=?',
                                 (spec.model_dump_json(), row['id']))
                    conn.execute('UPDATE assignments SET rules_overrides=?,grandfathered_items=? WHERE id=?',
                                 (json.dumps(overrides, sort_keys=True), json.dumps(equipment_ids), row['assignment_id']))
            conn.execute('UPDATE campaigns SET ruleset=?,rules_revision=rules_revision+1,revision=revision+1 WHERE id=?',
                         (rules.model_dump_json(), campaign_id))
            conn.execute('DELETE FROM award_previews WHERE campaign_id=?', (campaign_id,))
            return _campaign(require_campaign(conn, campaign_id, uid), uid)

    def creation_rules(self, campaign_id, uid):
        """Read the current campaign policy for a newly bound wizard draft."""
        with read_snapshot(self.database) as conn:
            campaign = require_active(require_campaign(conn, campaign_id, uid))
            return {'id': campaign['id'], 'name': campaign['name'],
                    'ruleset': RuleSet.model_validate_json(campaign['ruleset']),
                    'rules_revision': campaign['rules_revision']}

    def complete_creation(self, conn, campaign_id, uid, character_id, expected_rules_revision):
        """Internal wizard completion hook; never expose arbitrary attachment.

        The wizard creates the immutable character identity in this same unit of
        work. Any rejected policy or membership check rolls both writes back.
        """
        if not conn.in_transaction:
            raise RuntimeError('Campaign character creation requires a transaction.')
        campaign = require_active(require_campaign(conn, campaign_id, uid))
        if expected_rules_revision != campaign['rules_revision']:
            raise CampaignError(409, 'Campaign rules changed. Restart creation using the current rules.')
        character = conn.execute('SELECT * FROM characters WHERE id=? AND owner_uid=?', (character_id, uid)).fetchone()
        if character is None:
            raise CampaignError(404, 'Character not found.')
        spec = CharacterSpec.model_validate_json(character['spec'])
        if spec.ruleset != RuleSet.model_validate_json(campaign['ruleset']):
            raise CampaignError(409, 'This character was not created with the campaign rules.')
        if self.data is None:
            raise CampaignError(400, 'Game data is required to validate a new campaign character.')
        from .content import CampaignContentError, validate_campaign_creation
        try:
            validate_campaign_creation(spec, RuleSet.model_validate_json(campaign['ruleset']), self.data)
        except CampaignContentError as exc:
            raise CampaignError(403, str(exc)) from exc
        identity = uuid4().hex
        try:
            conn.execute('INSERT INTO assignments(id,campaign_id,character_id,peer_shared,rules_overrides) VALUES(?,?,?,0,?)',
                         (identity, campaign_id, character_id, '{}'))
        except sqlite3.IntegrityError as exc:
            raise CampaignError(409, 'This character is already assigned to a campaign.') from exc
        _bump(conn, campaign_id)
        return {'id': identity, 'peer_shared': False, 'name': spec.name}

    def list_for(self, uid):
        with self.database.connect() as conn:
            rows = conn.execute('SELECT c.* FROM campaigns c JOIN members m ON m.campaign_id=c.id '
                                'WHERE m.uid=? ORDER BY c.status,c.name,c.id', (uid,)).fetchall()
            return [_campaign(row, uid) for row in rows]

    def detail(self, campaign_id, uid):
        with read_snapshot(self.database) as conn:
            campaign = require_campaign(conn, campaign_id, uid)
            is_referee = campaign['referee_uid'] == uid
            members = [
                {'id': row['id'], 'name': row['display_name'], 'display_name': row['display_name'],
                 'is_self': row['uid'] == uid, 'is_referee': row['uid'] == campaign['referee_uid']}
                for row in conn.execute('SELECT * FROM members WHERE campaign_id=? ORDER BY display_name,id', (campaign_id,))
            ]
            assignments = []
            if campaign['status'] == 'active':
                rows = conn.execute(
                    'SELECT a.*,ch.owner_uid,ch.spec,ch.revision,m.display_name FROM assignments a '
                    'JOIN characters ch ON ch.id=a.character_id '
                    'JOIN members m ON m.campaign_id=a.campaign_id AND m.uid=ch.owner_uid '
                    'WHERE a.campaign_id=? ORDER BY m.display_name,a.id', (campaign_id,),
                ).fetchall()
                for row in rows:
                    spec = CharacterSpec.model_validate_json(row['spec'])
                    is_owner = row['owner_uid'] == uid
                    can_view = is_owner or is_referee or bool(row['peer_shared'])
                    entry = {'id': row['id'], 'name': spec.name, 'display_name': row['display_name'],
                             'can_view': can_view, 'can_manage': is_referee,
                             'is_owner': is_owner, 'peer_shared': bool(row['peer_shared'])}
                    if can_view:
                        entry.update(revision=row['revision'], spec=campaign_spec(spec),
                                     rules_overrides=json.loads(row['rules_overrides']))
                    assignments.append(entry)
            requests = []
            invitations = []
            if is_referee:
                requests = [dict(row) for row in conn.execute(
                    "SELECT id,display_name,status FROM join_requests WHERE campaign_id=? AND status='pending' ORDER BY rowid",
                    (campaign_id,),
                )]
                invitations = [{**dict(row), 'revoked': bool(row['revoked'])} for row in conn.execute(
                    'SELECT id,expires_at,revoked FROM invitations WHERE campaign_id=? ORDER BY rowid DESC', (campaign_id,),
                )]
            nominations = [
                {'id': row['id'], 'display_name': row['display_name'], 'expires_at': row['expires_at'],
                 'status': row['status'], 'can_respond': row['nominee_uid'] == uid and row['expires_at'] > time.time()}
                for row in conn.execute(
                    "SELECT n.*,m.display_name FROM nominations n JOIN members m "
                    "ON m.campaign_id=n.campaign_id AND m.uid=n.nominee_uid "
                    "WHERE n.campaign_id=? AND n.status='pending'", (campaign_id,),
                )
            ]
            return {'campaign': _campaign(campaign, uid), 'members': members, 'assignments': assignments,
                    'join_requests': requests, 'nominations': nominations, 'invitations': invitations}

    def own_characters(self, uid):
        with self.database.connect() as conn:
            characters = [
                {'id': row['id'], 'name': CharacterSpec.model_validate_json(row['spec']).name,
                 'revision': row['revision'], 'assigned': row['assignment_id'] is not None}
                for row in conn.execute('SELECT ch.*,a.id AS assignment_id FROM characters ch '
                                        'LEFT JOIN assignments a ON a.character_id=ch.id WHERE ch.owner_uid=?',
                                        (uid,))
            ]
        return sorted(characters, key=lambda c: (c['name'].casefold(), c['id']))

    def invite(self, campaign_id, uid):
        token = secrets.token_urlsafe(32)
        invitation = {'id': uuid4().hex, 'token': token, 'expires_at': int(time.time()) + INVITATION_LIFETIME}
        with self.database.transaction() as conn:
            require_active(require_campaign(conn, campaign_id, uid, referee=True))
            conn.execute('INSERT INTO invitations(id,campaign_id,token_hash,expires_at,revoked) VALUES(?,?,?,?,0)',
                         (invitation['id'], campaign_id, hashlib.sha256(token.encode()).hexdigest(), invitation['expires_at']))
        return invitation

    def revoke_invitation(self, campaign_id, uid, invitation_id):
        with self.database.transaction() as conn:
            require_active(require_campaign(conn, campaign_id, uid, referee=True))
            result = conn.execute('UPDATE invitations SET revoked=1 WHERE id=? AND campaign_id=?', (invitation_id, campaign_id))
            if not result.rowcount:
                raise CampaignError(404, 'Invitation not found.')

    def invitation(self, token, uid):
        with read_snapshot(self.database) as conn:
            invitation = _invitation(conn, token)
            membership = conn.execute('SELECT 1 FROM members WHERE campaign_id=? AND uid=?',
                                      (invitation['campaign_id'], uid)).fetchone()
            pending = conn.execute("SELECT 1 FROM join_requests WHERE campaign_id=? AND uid=? AND status='pending'",
                                   (invitation['campaign_id'], uid)).fetchone()
            return {'campaign': {'id': invitation['campaign_id'], 'name': invitation['name'], 'status': invitation['status']},
                    'already_member': membership is not None, 'requested': pending is not None,
                    'expires_at': invitation['expires_at']}

    def request_join(self, token, uid):
        display_name = _username(self.database, uid)
        with self.database.transaction() as conn:
            invitation = _invitation(conn, token)
            campaign_id = invitation['campaign_id']
            if conn.execute('SELECT 1 FROM members WHERE campaign_id=? AND uid=?', (campaign_id, uid)).fetchone():
                raise CampaignError(409, 'You are already a member of this campaign.')
            request = conn.execute("SELECT id,status FROM join_requests WHERE campaign_id=? AND uid=? AND status='pending'",
                                   (campaign_id, uid)).fetchone()
            if request:
                return dict(request)
            identity = uuid4().hex
            conn.execute("INSERT INTO join_requests(id,campaign_id,uid,display_name,status) VALUES(?,?,?,?,'pending')",
                         (identity, campaign_id, uid, display_name))
            return {'id': identity, 'status': 'pending'}

    def review_join(self, campaign_id, uid, request_id, approve):
        with self.database.transaction() as conn:
            require_active(require_campaign(conn, campaign_id, uid, referee=True))
            request = conn.execute('SELECT * FROM join_requests WHERE id=? AND campaign_id=?', (request_id, campaign_id)).fetchone()
            if request is None:
                raise CampaignError(404, 'Join request not found.')
            if request['status'] != 'pending':
                raise CampaignError(409, 'This join request has already been reviewed.')
            status = 'approved' if approve else 'declined'
            conn.execute('UPDATE join_requests SET status=? WHERE id=?', (status, request_id))
            if approve:
                conn.execute('INSERT INTO members(campaign_id,uid,display_name,id) VALUES(?,?,?,?)',
                             (campaign_id, request['uid'], request['display_name'], uuid4().hex))
                _bump(conn, campaign_id)
            return {'id': request_id, 'status': status}

    def assign(self, campaign_id, uid, character_id):
        """Existing characters cannot join a campaign; use its creation wizard."""
        with read_snapshot(self.database) as conn:
            require_active(require_campaign(conn, campaign_id, uid))
            raise CampaignError(403, 'Create a new character for this campaign. Existing characters cannot be added.')

    def set_sharing(self, campaign_id, uid, assignment_id, shared):
        if not isinstance(shared, bool):
            raise CampaignError(400, 'Sharing must be enabled or disabled.')
        with self.database.transaction() as conn:
            require_active(require_campaign(conn, campaign_id, uid))
            assignment = _assignment(conn, campaign_id, assignment_id)
            if assignment['owner_uid'] != uid:
                raise CampaignError(403, 'Only the character owner can change sharing.')
            if bool(assignment['peer_shared']) != shared:
                conn.execute('UPDATE assignments SET peer_shared=? WHERE id=?', (int(shared), assignment_id))
                _bump(conn, campaign_id)
            return {'id': assignment_id, 'peer_shared': shared}

    def withdraw(self, campaign_id, uid, assignment_id):
        with self.database.transaction() as conn:
            campaign = require_active(require_campaign(conn, campaign_id, uid))
            assignment = _assignment(conn, campaign_id, assignment_id)
            if assignment['owner_uid'] != uid and campaign['referee_uid'] != uid:
                raise CampaignError(403, 'Only the owner or referee can withdraw this character.')
            conn.execute('DELETE FROM assignments WHERE id=?', (assignment_id,))

    def remove_member(self, campaign_id, uid, member_uid):
        """The historical parameter name denotes an opaque membership ID."""
        with self.database.transaction() as conn:
            campaign = require_active(require_campaign(conn, campaign_id, uid, referee=True))
            member = conn.execute('SELECT * FROM members WHERE campaign_id=? AND id=?', (campaign_id, member_uid)).fetchone()
            if member is None:
                raise CampaignError(404, 'Member not found.')
            if member['uid'] == campaign['referee_uid']:
                raise CampaignError(409, 'Hand over or archive the campaign before leaving.')
            self._remove_member(conn, campaign_id, member['uid'])

    @staticmethod
    def _remove_member(conn, campaign_id, member_uid):
        conn.execute('DELETE FROM assignments WHERE campaign_id=? AND character_id IN '
                     '(SELECT id FROM characters WHERE owner_uid=?)', (campaign_id, member_uid))
        conn.execute('DELETE FROM members WHERE campaign_id=? AND uid=?', (campaign_id, member_uid))
        conn.execute("UPDATE nominations SET status='cancelled' WHERE campaign_id=? AND nominee_uid=? AND status='pending'",
                     (campaign_id, member_uid))
        _bump(conn, campaign_id)

    def leave(self, campaign_id, uid):
        with self.database.transaction() as conn:
            campaign = require_campaign(conn, campaign_id, uid)
            if campaign['status'] == 'active' and campaign['referee_uid'] == uid:
                raise CampaignError(409, 'Hand over or archive the campaign before leaving.')
            self._remove_member(conn, campaign_id, uid)

    def nominate(self, campaign_id, uid, member_uid):
        with self.database.transaction() as conn:
            campaign = require_active(require_campaign(conn, campaign_id, uid, referee=True))
            member = conn.execute('SELECT * FROM members WHERE campaign_id=? AND id=?', (campaign_id, member_uid)).fetchone()
            if member is None:
                raise CampaignError(404, 'Member not found.')
            if member['uid'] == campaign['referee_uid']:
                raise CampaignError(409, 'Choose another campaign member.')
            conn.execute("UPDATE nominations SET status='cancelled' WHERE campaign_id=? AND status='pending'", (campaign_id,))
            identity, expiry = uuid4().hex, int(time.time()) + NOMINATION_LIFETIME
            conn.execute("INSERT INTO nominations(id,campaign_id,nominee_uid,expires_at,status) VALUES(?,?,?,?,'pending')",
                         (identity, campaign_id, member['uid'], expiry))
            return {'id': identity, 'display_name': member['display_name'], 'expires_at': expiry, 'status': 'pending'}

    def respond_nomination(self, campaign_id, uid, nomination_id, accept):
        with self.database.transaction() as conn:
            require_active(require_campaign(conn, campaign_id, uid))
            nomination = conn.execute('SELECT * FROM nominations WHERE id=? AND campaign_id=?', (nomination_id, campaign_id)).fetchone()
            if nomination is None:
                raise CampaignError(404, 'Nomination not found.')
            if nomination['nominee_uid'] != uid:
                raise CampaignError(403, 'Only the nominated member can respond.')
            if nomination['status'] != 'pending' or nomination['expires_at'] <= time.time():
                raise CampaignError(409, 'This nomination has expired or is no longer pending.')
            status = 'accepted' if accept else 'declined'
            conn.execute('UPDATE nominations SET status=? WHERE id=?', (status, nomination_id))
            if accept:
                conn.execute('UPDATE campaigns SET referee_uid=?,revision=revision+1 WHERE id=?', (uid, campaign_id))
                _invalidate(conn, campaign_id)
            return {'id': nomination_id, 'status': status}

    def cancel_nomination(self, campaign_id, uid, nomination_id):
        with self.database.transaction() as conn:
            require_active(require_campaign(conn, campaign_id, uid, referee=True))
            nomination = conn.execute('SELECT * FROM nominations WHERE id=? AND campaign_id=?', (nomination_id, campaign_id)).fetchone()
            if nomination is None:
                raise CampaignError(404, 'Nomination not found.')
            if nomination['status'] != 'pending':
                raise CampaignError(409, 'This nomination is no longer pending.')
            conn.execute("UPDATE nominations SET status='cancelled' WHERE id=?", (nomination_id,))

    def rename(self, campaign_id, uid, name):
        name = _text(name, 'Campaign name', CAMPAIGN_NAME_MAX)
        with self.database.transaction() as conn:
            require_active(require_campaign(conn, campaign_id, uid, referee=True))
            conn.execute('UPDATE campaigns SET name=? WHERE id=?', (name, campaign_id))
            _bump(conn, campaign_id)
        return {'id': campaign_id, 'name': name}

    def archive(self, campaign_id, uid):
        with self.database.transaction() as conn:
            require_active(require_campaign(conn, campaign_id, uid, referee=True))
            _invalidate(conn, campaign_id)
            conn.execute('DELETE FROM assignments WHERE campaign_id=?', (campaign_id,))
            conn.execute("UPDATE campaigns SET status='archived',revision=revision+1 WHERE id=?", (campaign_id,))

    def sheet(self, campaign_id, uid, assignment_id):
        with read_snapshot(self.database) as conn:
            campaign = require_active(require_campaign(conn, campaign_id, uid))
            assignment = _assignment(conn, campaign_id, assignment_id)
            is_owner = assignment['owner_uid'] == uid
            is_referee = campaign['referee_uid'] == uid
            if not (is_owner or is_referee or assignment['peer_shared']):
                raise CampaignError(403, 'This character is not shared with other players.')
            spec = campaign_spec(CharacterSpec.model_validate_json(assignment['spec']))
            return {'spec': spec,
                    'assignment': {'id': assignment_id, 'peer_shared': bool(assignment['peer_shared']),
                                   'is_owner': is_owner, 'can_manage': is_referee, 'can_view': True,
                                   'rules_overrides': json.loads(assignment['rules_overrides'])},
                    'character': {'id': assignment['character_id'], 'name': spec.name, 'revision': assignment['revision']}}
