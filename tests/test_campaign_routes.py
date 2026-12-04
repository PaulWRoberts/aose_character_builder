"""Campaign HTTP boundaries, including the complete referee/player flow."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aose.web.app import create_app
from aose.web.auth.config import AuthConfig
from aose.web.auth.verify import FakeVerifier, VerifiedUser
from tests.conftest import create_campaign_as, give_username, request_join_as

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def hosted(tmp_path):
    whitelist = tmp_path / 'whitelist.txt'
    whitelist.write_text('alice@example.org\nbob@example.org\neve@example.org', encoding='utf-8')
    cfg = AuthConfig(session_secret='campaign-http-tests', whitelist_path=whitelist,
                     users_root=tmp_path / 'users', firebase_project_id='demo',
                     firebase_api_key='k', firebase_auth_domain='demo.firebaseapp.com',
                     use_emulator=True, emulator_host='localhost:9099', cookie_secure=False)
    tokens = {name: VerifiedUser(uid=f'uid-{name}', email=f'{name}@example.org', email_verified=True)
              for name in ('alice', 'bob', 'eve')}
    app = create_app(data_dir=ROOT / 'data', auth_config=cfg,
                     auth_verifier=FakeVerifier(tokens), examples_dir=ROOT / 'examples')
    clients = {name: TestClient(app, follow_redirects=False) for name in tokens}
    for name, client in clients.items():
        assert client.post('/login/session', json={'idToken': name}).status_code == 200
        give_username(app.state.database, f'uid-{name}', name.capitalize())
    return app, clients


def csrf(client, url='/campaigns'):
    response = client.get(url)
    assert response.status_code == 200, response.text
    return re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)


def create_campaign(client):
    response = client.post('/campaigns', data={'csrf': csrf(client), 'name': 'The Black March'})
    assert response.status_code == 303, response.text
    return response.headers['location']


def seeded_id(app, uid, name='Thorin'):
    """The random id the hosted seed gave an example character."""
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import list_character_ids, load_character
    owner = HostedCharacters(app.state.database, uid)
    return next(cid for cid in list_character_ids(owner) if load_character(cid, owner).name == name)


def complete_created_character(app, campaign_id, uid, slug):
    """Fixture seam for the internal, transactional wizard completion hook."""
    from aose.campaigns.service import CampaignService
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import load_character, save_character
    service = CampaignService(app.state.database, app.state.game_data)
    owner = HostedCharacters(app.state.database, uid)
    policy = service.creation_rules(campaign_id, uid)
    spec = load_character(slug, owner)
    spec.ruleset = policy['ruleset']
    with app.state.database.transaction() as conn:
        identity = save_character(slug, spec, owner)
        return service.complete_creation(conn, campaign_id, uid, identity, policy['rules_revision'])


def test_campaigns_require_auth_and_are_absent_locally(tmp_path):
    local = TestClient(create_app(data_dir=ROOT / 'data', characters_dir=tmp_path / 'characters',
                                  examples_dir=tmp_path / 'empty', seed_from_examples=False))
    assert local.get('/campaigns').status_code == 404
    assert 'href="/campaigns"' not in local.get('/').text


def test_csrf_and_membership_boundaries(hosted):
    app, clients = hosted
    alice, bob = clients['alice'], clients['bob']
    assert alice.post('/campaigns', data={'name': 'Forgery'}).status_code == 403
    campaign = create_campaign(alice)
    assert alice.get(campaign).headers['cache-control'] == 'private, no-store'
    assert bob.get(campaign).status_code == 404
    response = bob.post(campaign + '/archive', data={'csrf': csrf(bob)})
    assert response.status_code == 404
    assert response.headers['cache-control'] == 'private, no-store'


def test_invitation_get_does_not_admit_and_full_award_workflow(hosted):
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import load_character, save_character

    app, clients = hosted
    thorin = seeded_id(app, 'uid-bob')
    alice, bob = clients['alice'], clients['bob']
    campaign = create_campaign(alice)
    response = alice.post(campaign + '/invitations', data={'csrf': csrf(alice)})
    assert response.status_code == 200
    invitation = re.search(r'data-invitation-path="([^"]+)"', response.text).group(1)
    assert bob.get(invitation).status_code == 200
    assert bob.get(campaign).status_code == 404
    response = bob.post(invitation, data={'csrf': csrf(bob, invitation)})
    assert response.status_code == 303
    html = alice.get(campaign).text
    request_id = re.search(r'/requests/([^/]+)/approve', html).group(1)
    assert alice.post(campaign + f'/requests/{request_id}/approve',
                      data={'csrf': csrf(alice)}).status_code == 303
    bob_store = HostedCharacters(app.state.database, 'uid-bob')
    spec = load_character(thorin, bob_store)
    spec.notes = 'SECRET PERSONAL DIARY'
    save_character(thorin, spec, bob_store)
    assert bob.post(campaign + '/assign', data={'csrf': csrf(bob), 'slug': thorin}).status_code == 404
    complete_created_character(app, campaign.rsplit('/', 1)[-1], 'uid-bob', thorin)
    roster = alice.get(campaign).text
    assignment_id = re.search(r'/characters/([^/" ]+)"', roster).group(1)
    sheet = alice.get(campaign + '/characters/' + assignment_id)
    assert sheet.status_code == 200
    assert 'SECRET PERSONAL DIARY' not in sheet.text
    assert '/notes/set' not in sheet.text
    assert 'uid-bob' not in roster
    assert 'bob@example.org' not in roster
    assert bob.post(campaign + '/archive', data={'csrf': csrf(bob)}).status_code == 403
    assert alice.get(campaign + '/awards/new').status_code == 200
    assert alice.post(campaign + '/awards/allocate', data={
        'csrf': csrf(alice), 'recipient': assignment_id,
    }).status_code == 200
    response = alice.post(campaign + '/awards/preview', data={
        'csrf': csrf(alice), 'recipient': assignment_id, 'xp_mode': 'each', 'xp_amount': '100',
        'coin_mode': 'each', 'coin_gp': '12', 'session_label': 'Session 1', 'reason': 'The crypt',
    })
    assert response.status_code == 303, response.text
    preview_url = response.headers['location']
    assert '100' in alice.get(preview_url).text
    op = preview_url.rsplit('/', 1)[-1]
    response = alice.post(campaign + f'/awards/{op}/confirm', data={'csrf': csrf(alice)})
    assert response.status_code == 303, response.text
    receipt_url = response.headers['location']
    assert alice.get(receipt_url).status_code == 200
    assert bob.get(receipt_url).status_code == 200
    after = load_character(thorin, bob_store)
    assert sum(c.count for c in after.coins if c.denom == 'gp') >= 12
    assert alice.post(campaign + f'/awards/{op}/confirm', data={'csrf': csrf(alice)}).status_code == 303
    assert load_character(thorin, bob_store) == after
    assert bob.post(campaign + '/leave', data={'csrf': csrf(bob), 'confirm_exit': 'yes'}).status_code == 303
    assert bob.get(campaign).status_code == 404
    assert bob.get(receipt_url).status_code == 200


def test_party_xp_requires_explicit_remainder(hosted):
    app, clients = hosted
    thorin = seeded_id(app, 'uid-alice')
    alice = clients['alice']
    campaign = create_campaign(alice)
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import list_character_ids, load_character, save_character
    owner = HostedCharacters(app.state.database, 'uid-alice')
    second = load_character(thorin, owner)
    second.name = 'Second Adventurer'
    save_character('second', second, owner)
    slugs = list_character_ids(owner)[:2]
    assert len(slugs) == 2
    for slug in slugs:
        complete_created_character(app, campaign.rsplit('/', 1)[-1], 'uid-alice', slug)
    with app.state.database.connect() as conn:
        ids = [r['id'] for r in conn.execute('SELECT id FROM assignments')]
    data = {'csrf': csrf(alice), 'recipient': ids, 'xp_mode': 'party', 'xp_amount': '5'}
    assert alice.post(campaign + '/awards/preview', data=data).status_code == 400
    data['xp_extra_' + ids[0]] = '1'
    assert alice.post(campaign + '/awards/preview', data=data).status_code == 303


def test_referee_hp_is_versioned_and_deduplicated(hosted):
    import uuid
    from aose.campaigns.service import CampaignService
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import load_character
    app, clients = hosted
    thorin = seeded_id(app, 'uid-alice')
    alice = clients['alice']
    service = CampaignService(app.state.database)
    campaign = create_campaign_as(service, 'uid-alice', 'Health test', 'Referee')['id']
    assignment = complete_created_character(app, campaign, 'uid-alice', thorin)['id']
    owner = HostedCharacters(app.state.database, 'uid-alice')
    revision = owner.revision(thorin)
    data = {'csrf': csrf(alice), 'action': 'damage', 'amount': '2',
            'revision': revision, 'operation_id': uuid.uuid4().hex}
    target = f'/campaigns/{campaign}/characters/{assignment}/hp'
    response = alice.post(target, data=data)
    assert response.status_code == 303
    assert 'Health receipt' in alice.get(response.headers['location']).text
    assert load_character(thorin, owner).damage_taken == 2
    assert alice.post(target, data=data).status_code == 303
    assert load_character(thorin, owner).damage_taken == 2
    data['operation_id'] = uuid.uuid4().hex
    assert alice.post(target, data=data).status_code == 409
    assert load_character(thorin, owner).damage_taken == 2


def test_peer_view_and_index_sharing_are_owner_controlled(hosted):
    from aose.campaigns.service import CampaignService
    app, clients = hosted
    thorin = seeded_id(app, 'uid-bob')
    alice, bob, eve = (clients[name] for name in ('alice', 'bob', 'eve'))
    service = CampaignService(app.state.database)
    cid = create_campaign_as(service, 'uid-alice', 'Privacy test', 'Referee')['id']
    token = service.invite(cid, 'uid-alice')['token']
    for name in ('bob', 'eve'):
        request = request_join_as(service, token, f'uid-{name}', name.capitalize())
        service.review_join(cid, 'uid-alice', request['id'], True)
    aid = complete_created_character(app, cid, 'uid-bob', thorin)['id']
    url = f'/campaigns/{cid}/characters/{aid}'
    assert eve.get(url).status_code == 403
    assert 'Private' in eve.get('/campaigns/' + cid).text
    index = bob.get('/').text
    assert 'Privacy test' in index and 'Share with players' in index
    assert bob.post(url + '/sharing', data={'csrf': csrf(bob), 'shared': '1'}).status_code == 303
    assert eve.get(url).status_code == 200
    assert eve.get(url + '?print=1').status_code == 200
    assert eve.post(url + '/sharing', data={'csrf': csrf(eve), 'shared': '0'}).status_code == 403
    assert bob.post(url + '/withdraw', data={'csrf': csrf(bob)}).status_code == 400
    assert 'Danger' in bob.get(url + '/withdraw').text
    assert bob.post(url + '/withdraw', data={'csrf': csrf(bob), 'confirm_exit': 'yes'}).status_code == 303
    assert eve.get(url).status_code == 404


def test_award_item_bundle_form_and_reversal(hosted):
    from aose.campaigns.service import CampaignService
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import load_character
    app, clients = hosted
    thorin = seeded_id(app, 'uid-alice')
    alice = clients['alice']
    service = CampaignService(app.state.database)
    cid = create_campaign_as(service, 'uid-alice', 'Treasure', 'Referee')['id']
    aid = complete_created_character(app, cid, 'uid-alice', thorin)['id']
    owner = HostedCharacters(app.state.database, 'uid-alice')
    before = load_character(thorin, owner)
    item = next(i for i in app.state.game_data.items.values()
                if i.item_type == 'ammunition' and getattr(i, 'bundle_count', 1) > 1)
    prefix = f'grant_{aid}_'
    response = alice.post(f'/campaigns/{cid}/awards/preview', data={
        'csrf': csrf(alice), 'recipient': aid, 'xp_mode': 'each', 'xp_amount': '0',
        prefix + 'kind': 'item', prefix + 'catalog_id': item.id,
        prefix + 'quantity': '2', prefix + 'unit': 'bundles',
    })
    assert response.status_code == 303, response.text
    preview = alice.get(response.headers['location'])
    assert item.name in preview.text
    operation_id = response.headers['location'].rsplit('/', 1)[-1]
    confirmed = alice.post(f'/campaigns/{cid}/awards/{operation_id}/confirm', data={'csrf': csrf(alice)})
    assert confirmed.status_code == 303
    after = load_character(thorin, owner)
    count = lambda spec: sum(i.count for i in spec.items if i.catalog_id == item.id)
    assert count(after) - count(before) == 2 * item.bundle_count
    html = alice.get(confirmed.headers['location']).text
    reversal_id = re.search(r'name="reversal_id" value="([^"]+)"', html).group(1)
    reversed_award = alice.post(f'/campaigns/{cid}/awards/{operation_id}/reverse', data={
        'csrf': csrf(alice), 'reversal_id': reversal_id,
    })
    assert reversed_award.status_code == 303, reversed_award.text
    assert load_character(thorin, owner) == before


def test_preview_displays_resolved_charges_values_and_scroll_contents(hosted):
    from aose.campaigns.service import CampaignService
    from aose.campaigns.awards import AwardsService
    app, clients = hosted
    thorin = seeded_id(app, 'uid-alice')
    alice = clients['alice']
    service = CampaignService(app.state.database)
    cid = create_campaign_as(service, 'uid-alice', 'Exact preview', 'Referee')['id']
    aid = complete_created_character(app, cid, 'uid-alice', thorin)['id']
    data = app.state.game_data
    wand = next(i for i in data.items.values() if getattr(i, 'charge_dice', None))
    spell = next(s for s in data.spells.values() if s.level > 0 and any(
        data.spell_lists[lid].caster_type == 'arcane' for lid in s.spell_lists if lid in data.spell_lists))
    preview = AwardsService(app.state.database, data).preview(cid, 'uid-alice', [{
        'assignment_id': aid, 'grants': [
            {'kind': 'gem', 'value': 50}, {'kind': 'jewellery', 'value': 700, 'damaged': True},
            {'kind': 'magic_item', 'catalog_id': wand.id},
            {'kind': 'spell_source', 'source_kind': 'scroll', 'caster_type': 'arcane', 'spell_ids': [spell.id]},
        ],
    }])
    body = alice.get(f'/campaigns/{cid}/awards/' + preview['id']).text
    assert '50 GP per piece' in body
    assert '700 GP per piece' in body and 'damaged' in body
    resolved = next(i for i in preview['recipients'][0]['details']['items'] if i.get('charges_max') is not None)
    assert f'Charges: {resolved["charges_remaining"]} / {resolved["charges_max"]}' in body
    assert 'Spells: ' + spell.id in body


def _assigned_character(app, clients):
    from aose.campaigns.service import CampaignService
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import load_character, save_character
    thorin = seeded_id(app, 'uid-bob')
    owner = HostedCharacters(app.state.database, 'uid-bob')
    spec = load_character(thorin, owner)
    spec.campaign = 'Home table'
    save_character(thorin, spec, owner)
    service = CampaignService(app.state.database)
    cid = create_campaign_as(service, 'uid-alice', 'The Black March', 'Referee')['id']
    token = service.invite(cid, 'uid-alice')['token']
    request = request_join_as(service, token, 'uid-bob', 'Bob')
    service.review_join(cid, 'uid-alice', request['id'], True)
    complete_created_character(app, cid, 'uid-bob', thorin)
    return thorin, cid


def test_hosted_sheet_shows_username(hosted):
    app, clients = hosted
    html = clients['bob'].get(f"/character/{seeded_id(app, 'uid-bob')}").text
    assert 'Player:' in html and 'Bob' in html and 'Local player' not in html


def test_assigned_sheet_uses_campaign_name(hosted):
    app, clients = hosted
    thorin, cid = _assigned_character(app, clients)
    html = clients['bob'].get(f'/character/{thorin}').text
    assert 'The Black March' in html
    assert 'Home table' not in html


def test_archived_campaign_falls_back_to_free_text(hosted):
    app, clients = hosted
    thorin, cid = _assigned_character(app, clients)
    with app.state.database.transaction() as conn:
        conn.execute("UPDATE campaigns SET status='archived' WHERE id=?", (cid,))
    html = clients['bob'].get(f'/character/{thorin}').text
    assert 'Home table' in html and 'campaign-free' in html
    assert f'/campaigns/{cid}' not in html  # no Campaign row link to the archived campaign
    assert 'The Black March' not in html.split('Campaign:')[1].split('</div>')[0]


def test_campaign_identity_marks_referee(hosted):
    from aose.campaigns.service import campaign_identity
    app, clients = hosted
    thorin, cid = _assigned_character(app, clients)
    with app.state.database.connect() as conn:
        assert campaign_identity(conn, thorin, 'uid-alice')['is_referee'] is True
        assert campaign_identity(conn, thorin, 'uid-bob')['is_referee'] is False
        assert campaign_identity(conn, 'nope', 'uid-bob') is None


def test_free_text_campaign_rejected_when_assigned(hosted):
    app, clients = hosted
    thorin, cid = _assigned_character(app, clients)
    payload = clients['bob'].get(f'/character/{thorin}', headers={'X-AOSE-SPA': '1', 'Accept': 'application/json'}).json()
    version = payload['versions'][thorin]
    stamp = {'revision': version['revision'], 'character_identity': version['identity']}
    response = clients['bob'].post(f'/character/{thorin}/campaign', data={'campaign': 'Elsewhere', **stamp})
    assert response.status_code == 409
    assert 'comes from there' in response.text
    # the sheet offers no free-text edit while assigned
    assert 'action="/character/' + thorin + '/campaign"' not in clients['bob'].get(f'/character/{thorin}').text


def test_hosted_rename_with_client_stamped_version(hosted):
    """InlineEdit builds its form on click, so the server never stamps it; the
    app stamps the revision from the payload's versions (stampVersion)."""
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import load_character
    app, clients = hosted
    thorin = seeded_id(app, 'uid-bob')
    payload = clients['bob'].get(f'/character/{thorin}', headers={'X-AOSE-SPA': '1', 'Accept': 'application/json'}).json()
    version = payload['versions'][thorin]
    url = f'/character/{thorin}/name'
    assert clients['bob'].post(url, data={'name': 'Thráin'}).status_code == 409
    response = clients['bob'].post(url, data={'name': 'Thráin', 'revision': version['revision'],
                                              'character_identity': version['identity']})
    assert response.status_code == 303
    assert response.headers['location'] == f'/character/{thorin}'
    assert load_character(thorin, HostedCharacters(app.state.database, 'uid-bob')).name == 'Thráin'


def test_rename_next_is_local_only(hosted):
    app, clients = hosted
    thorin, cid = _assigned_character(app, clients)
    alice = clients['alice']
    token = csrf(alice, f'/campaigns/{cid}')
    base = {'csrf': token, 'name': 'Renamed'}
    response = alice.post(f'/campaigns/{cid}/name', data={**base, 'next': 'https://evil.example'})
    assert response.status_code == 303 and response.headers['location'] == f'/campaigns/{cid}'
    response = alice.post(f'/campaigns/{cid}/name', data={**base, 'next': f'/character/{thorin}'})
    assert response.headers['location'] == f'/character/{thorin}'
    response = alice.post(f'/campaigns/{cid}/name', data={**base, 'next': '//evil.example'})
    assert response.headers['location'] == f'/campaigns/{cid}'


def test_member_rename_route_403_and_empty_400(hosted):
    app, clients = hosted
    thorin, cid = _assigned_character(app, clients)
    bob = clients['bob']
    assert bob.post(f'/campaigns/{cid}/name', data={'csrf': csrf(bob, f'/campaigns/{cid}'), 'name': 'X'}).status_code == 403
    alice = clients['alice']
    assert alice.post(f'/campaigns/{cid}/name', data={'csrf': csrf(alice, f'/campaigns/{cid}'), 'name': ' '}).status_code == 400


def test_sheet_rename_round_trip(hosted):
    """A referee who owns an assigned character renames the campaign from the sheet."""
    from aose.campaigns.service import CampaignService
    app, clients = hosted
    thorin = seeded_id(app, 'uid-alice')
    service = CampaignService(app.state.database)
    cid = create_campaign_as(service, 'uid-alice', 'The Black March', 'Referee')['id']
    complete_created_character(app, cid, 'uid-alice', thorin)
    alice = clients['alice']
    payload = alice.get(f'/character/{thorin}', headers={'X-AOSE-SPA': '1', 'Accept': 'application/json'}).json()
    assert payload['data']['identity']['is_referee'] is True
    assert 'title="Edit Campaign name"' in alice.get(f'/character/{thorin}').text
    response = alice.post(f'/campaigns/{cid}/name', data={
        'csrf': payload['data']['campaign_csrf'], 'name': 'The Red March', 'next': f'/character/{thorin}'})
    assert response.headers['location'] == f'/character/{thorin}'
    assert 'The Red March' in alice.get(f'/character/{thorin}').text


def test_unidentified_award_peer_view_and_referee_identify(hosted):
    from aose.campaigns.service import CampaignService
    from aose.characters.database import HostedCharacters
    from aose.characters.storage import load_character
    app, clients = hosted
    thorin = seeded_id(app, 'uid-bob')
    alice, bob, eve = (clients[name] for name in ('alice', 'bob', 'eve'))
    service = CampaignService(app.state.database)
    cid = create_campaign_as(service, 'uid-alice', 'Mystery', 'Referee')['id']
    token = service.invite(cid, 'uid-alice')['token']
    for name in ('bob', 'eve'):
        request = request_join_as(service, token, f'uid-{name}', name.capitalize())
        service.review_join(cid, 'uid-alice', request['id'], True)
    aid = complete_created_character(app, cid, 'uid-bob', thorin)['id']
    url = f'/campaigns/{cid}/characters/{aid}'
    assert bob.post(url + '/sharing', data={'csrf': csrf(bob), 'shared': '1'}).status_code == 303
    prefix = f'grant_{aid}_'
    response = alice.post(f'/campaigns/{cid}/awards/preview', data={
        'csrf': csrf(alice), 'recipient': aid, 'xp_mode': 'each', 'xp_amount': '0',
        prefix + 'kind': ['magic_item', 'enchanted'],
        prefix + 'catalog_id': ['ring_protection_plus_1', ''],
        prefix + 'base_id': ['', 'sword'], prefix + 'enchantment_id': ['', 'sword_plus_1'],
        prefix + 'quantity': ['1', '1'], prefix + 'appearance': ['a plain iron band', ''],
        prefix + 'identified': ['0', '1'],
    })
    assert response.status_code == 303, response.text
    operation_id = response.headers['location'].rsplit('/', 1)[-1]
    assert alice.post(f'/campaigns/{cid}/awards/{operation_id}/confirm',
                      data={'csrf': csrf(alice)}).status_code == 303
    owner = HostedCharacters(app.state.database, 'uid-bob')
    spec = load_character(thorin, owner)
    ring = next(m for m in spec.magic_items if m.catalog_id == 'ring_protection_plus_1')
    assert not ring.identified and ring.appearance == 'a plain iron band'
    assert next(i for i in spec.items if i.enchantment_id == 'sword_plus_1').identified

    referee_page = alice.get(url).text
    assert 'Ring of Protection +1' in referee_page and 'Identify' in referee_page
    for viewer in (eve, bob):
        page = viewer.get(url).text
        assert 'Ring of Protection' not in page
        assert 'a plain iron band (unidentified)' in page
    assert 'Ring of Protection' not in bob.get(f'/character/{thorin}/print').text
    receipts = bob.get('/campaigns/receipts').text
    assert 'Ring of Protection' not in receipts

    potion = alice.post(f'/campaigns/{cid}/awards/preview', data={
        'csrf': csrf(alice), 'recipient': aid, 'xp_mode': 'each', 'xp_amount': '0',
        prefix + 'kind': 'magic_item', prefix + 'catalog_id': 'potion_clairaudience',
        prefix + 'quantity': '1', prefix + 'identified': '0', prefix + 'appearance': ''})
    assert potion.status_code == 303, potion.text
    assert alice.post(potion.headers['location'] + '/confirm', data={'csrf': csrf(alice)}).status_code == 303
    revision = owner.revision(thorin)
    page = alice.get(url).text
    ops = re.findall(r'name="operation_id" value="([^"]+)"', page)
    assert len(ops) == 2 and len(set(ops)) == 2   # one operation per Identify form
    assert 'name="reason"' in page
    ring_form = next(f for f in re.findall(r'<form[^>]*/identify".*?</form>', page, re.S)
                     if ring.instance_id in f)
    op = re.search(r'name="operation_id" value="([^"]+)"', ring_form).group(1)
    identified = alice.post(url + '/identify', data={
        'csrf': csrf(alice), 'instance_id': ring.instance_id, 'revision': revision,
        'operation_id': op, 'reason': 'Sage consulted'})
    assert identified.status_code == 303, identified.text
    receipt_page = alice.get(identified.headers['location']).text
    assert 'Identification receipt' in receipt_page and 'Sage consulted' in receipt_page
    assert next(m for m in load_character(thorin, owner).magic_items
                if m.instance_id == ring.instance_id).identified
    assert eve.post(url + '/identify', data={
        'csrf': csrf(eve), 'instance_id': ring.instance_id, 'revision': revision + 1,
        'operation_id': 'x'}).status_code in (403, 404)
