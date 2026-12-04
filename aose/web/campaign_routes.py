"""Hosted campaign forms. Destination ownership is always resolved by services."""
from __future__ import annotations

import re
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.routing import APIRoute

from aose.campaigns.awards import AwardsService
from aose.campaigns.service import CampaignError, CampaignService
from aose.characters import load_settings
from aose.engine.hp import current_hp, max_hp
from aose.models import Animal, MagicItem, Vehicle
from aose.sheet.view import build_sheet
from aose.web.auth.workspace import current_uid
from aose.web.print_render import render_print_sheet
from aose.web.spa import page
from aose.web.settings_routes import _content_keys, _ruleset_view_context, parse_ruleset_from_form

DENOMS = ('pp', 'gp', 'ep', 'sp', 'cp')
MAX_AMOUNT = 1_000_000_000


def csrf_token(request: Request) -> str:
    uid = current_uid(request)
    if request.session.get('campaign_csrf_uid') != uid or not request.session.get('campaign_csrf'):
        request.session['campaign_csrf_uid'] = uid
        request.session['campaign_csrf'] = secrets.token_urlsafe(32)
    return request.session['campaign_csrf']


async def _access(request: Request):
    if current_uid(request) is None:
        raise HTTPException(404, 'Campaign not found')
    if request.method == 'POST':
        form = await request.form()
        expected = request.session.get('campaign_csrf', '')
        supplied = str(form.get('csrf', ''))
        if (request.session.get('campaign_csrf_uid') != current_uid(request)
                or not expected or not secrets.compare_digest(supplied, expected)):
            raise HTTPException(403, 'This form has expired. Refresh the page and try again.')


class CampaignRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request):
            try:
                response = await original(request)
            except CampaignError as exc:
                response = render(request, 'campaigns/error',
                                  {'message': str(exc)}, status_code=exc.status)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        return handler


router = APIRouter(prefix='/campaigns', route_class=CampaignRoute, dependencies=[Depends(_access)])


def services(request):
    return (CampaignService(request.app.state.database, request.app.state.game_data),
            AwardsService(request.app.state.database, request.app.state.game_data))


# Keys the campaign templates never displayed. Jinja could hold them and print
# nothing; a JSON page payload would ship them to the browser, so strip them.
_PRIVATE_KEYS = frozenset({'spec', 'owner_uid', 'referee_uid', 'nominee_uid', 'uid'})


def _public(value):
    if isinstance(value, dict):
        return {k: _public(v) for k, v in value.items() if k not in _PRIVATE_KEYS}
    if isinstance(value, (list, tuple)):
        return [_public(v) for v in value]
    return value


def render(request, name, context=None, status_code=200):
    return page(request, name, _public({
        'csrf': csrf_token(request), 'denoms': DENOMS, **(context or {}),
    }), status_code=status_code)


def redirect(path):
    return RedirectResponse(path, status_code=303)


def integer(value, label, *, minimum=0, maximum=MAX_AMOUNT):
    try:
        result = int(str(value or '0'))
    except (ValueError, TypeError):
        raise CampaignError(400, f'{label} must be a whole number.')
    if not minimum <= result <= maximum:
        raise CampaignError(400, f'{label} must be between {minimum} and {maximum}.')
    return result


def _roster(request, campaign_id):
    service, _ = services(request)
    detail = service.detail(campaign_id, current_uid(request))
    for row in detail['assignments']:
        if row.get('spec') is not None:
            row['hp'] = current_hp(row['spec'], request.app.state.game_data)
            row['max_hp'] = max_hp(row['spec'], request.app.state.game_data)
        row['operation_id'] = uuid.uuid4().hex
    return detail


@router.get('', response_class=HTMLResponse)
async def index(request: Request):
    service, _ = services(request)
    return render(request, 'campaigns/index', {
        'campaigns': service.list_for(current_uid(request)),
        **_ruleset_view_context(request, load_settings(request.state.settings_path)),
    })


@router.post('')
async def create(request: Request):
    form = await request.form()
    service, _ = services(request)
    ruleset = (parse_ruleset_from_form(form, content_keys=_content_keys(request))
               if form.get('ruleset_form') == '1' else load_settings(request.state.settings_path))
    campaign = service.create(current_uid(request), str(form.get('name', '')), ruleset)
    return redirect('/campaigns/' + campaign['id'])


@router.get('/receipts', response_class=HTMLResponse)
async def personal_receipts(request: Request):
    _, awards = services(request)
    return render(request, 'campaigns/activity', {'entries': awards.personal_history(current_uid(request)),
                                                       'personal': True})


@router.get('/receipts/{operation_id}', response_class=HTMLResponse)
async def receipt(request: Request, operation_id: str):
    service, awards = services(request)
    result = awards.receipt(operation_id, current_uid(request))
    can_reverse = False
    try:
        campaign = service.detail(result['campaign_id'], current_uid(request))['campaign']
        can_reverse = campaign['is_referee'] and campaign['status'] == 'active' and result['kind'] == 'award'
    except CampaignError:
        pass
    return render(request, 'campaigns/receipt', {'receipt': result, 'can_reverse': can_reverse,
                                                    'reversal_id': uuid.uuid4().hex})


@router.get('/join/{token}', response_class=HTMLResponse)
async def invitation(request: Request, token: str):
    service, _ = services(request)
    return render(request, 'campaigns/join', {**service.invitation(token, current_uid(request)), 'token': token})


@router.post('/join/{token}')
async def join(request: Request, token: str):
    service, _ = services(request)
    service.request_join(token, current_uid(request))
    return redirect('/campaigns/join/' + token)


@router.get('/{campaign_id}', response_class=HTMLResponse)
async def campaign(request: Request, campaign_id: str):
    service, _ = services(request)
    detail = _roster(request, campaign_id)
    return render(request, 'campaigns/roster', detail)


@router.get('/{campaign_id}/rules', response_class=HTMLResponse)
async def campaign_rules(request: Request, campaign_id: str):
    from aose.models import RuleSet
    from aose.campaigns.policy import grandfather_reasons
    service, _ = services(request)
    detail = service.detail(campaign_id, current_uid(request))
    canonical = RuleSet.model_validate(detail['campaign']['ruleset'])
    for row in detail['assignments']:
        if row.get('rules_overrides') and row.get('spec') is not None:
            row['grandfather_reasons'] = grandfather_reasons(
                row['spec'], row['spec'].ruleset, canonical, request.app.state.game_data)
    return render(request, 'campaigns/rules', {**detail,
        **_ruleset_view_context(request, canonical),
        'saved': bool(request.query_params.get('saved')),
    })


@router.post('/{campaign_id}/rules')
async def campaign_rules_save(request: Request, campaign_id: str):
    service, _ = services(request)
    campaign = service.detail(campaign_id, current_uid(request))['campaign']
    if not campaign['is_referee']:
        raise CampaignError(403, 'Only the GM can change campaign rules.')
    form = await request.form()
    service.update_rules(campaign_id, current_uid(request),
        parse_ruleset_from_form(form, content_keys=_content_keys(request)),
        expected_revision=integer(form.get('rules_revision'), 'Rules revision', minimum=1))
    return redirect(f'/campaigns/{campaign_id}/rules?saved=1')


@router.post('/{campaign_id}/characters/new')
async def new_character(request: Request, campaign_id: str):
    service, _ = services(request)
    service.creation_rules(campaign_id, current_uid(request))
    request.session['campaign_wizard_start'] = campaign_id
    return redirect(f'/wizard/new?campaign_id={campaign_id}')


@router.post('/{campaign_id}/invitations')
async def invite(request: Request, campaign_id: str):
    service, _ = services(request)
    result = service.invite(campaign_id, current_uid(request))
    return render(request, 'campaigns/invitation', {'campaign_id': campaign_id,
        'invitation': result, 'invitation_path': '/campaigns/join/' + result['token'],
        'invitation_url': str(request.url_for('invitation', token=result['token']))})


@router.post('/{campaign_id}/invitations/{invitation_id}/revoke')
async def revoke(request: Request, campaign_id: str, invitation_id: str):
    service, _ = services(request)
    service.revoke_invitation(campaign_id, current_uid(request), invitation_id)
    return redirect('/campaigns/' + campaign_id)


@router.post('/{campaign_id}/requests/{request_id}/{decision}')
async def review_join(request: Request, campaign_id: str, request_id: str, decision: str):
    if decision not in ('approve', 'decline'):
        raise HTTPException(404)
    service, _ = services(request)
    service.review_join(campaign_id, current_uid(request), request_id, decision == 'approve')
    return redirect('/campaigns/' + campaign_id)


@router.post('/{campaign_id}/characters/{assignment_id}/sharing')
async def sharing(request: Request, campaign_id: str, assignment_id: str):
    service, _ = services(request)
    form = await request.form()
    service.set_sharing(campaign_id, current_uid(request), assignment_id, form.get('shared') == '1')
    return redirect('/campaigns/' + campaign_id)


@router.post('/{campaign_id}/characters/{assignment_id}/withdraw')
async def withdraw(request: Request, campaign_id: str, assignment_id: str):
    service, _ = services(request)
    _withdraw_target(request, campaign_id, assignment_id)
    form = await request.form()
    if form.get('confirm_exit') != 'yes':
        raise CampaignError(400, 'Confirm this danger action before removing the character from its campaign.')
    service.withdraw(campaign_id, current_uid(request), assignment_id)
    return redirect('/campaigns/' + campaign_id)


@router.get('/{campaign_id}/characters/{assignment_id}/withdraw', response_class=HTMLResponse)
async def withdraw_confirmation(request: Request, campaign_id: str, assignment_id: str):
    detail, target = _withdraw_target(request, campaign_id, assignment_id)
    return render(request, 'campaigns/leave', {'campaign': detail['campaign'],
        'character': target, 'action': f'/campaigns/{campaign_id}/characters/{assignment_id}/withdraw'})


def _withdraw_target(request, campaign_id, assignment_id):
    detail = _roster(request, campaign_id)
    target = next((r for r in detail['assignments'] if r['id'] == assignment_id), None)
    if target is None:
        raise CampaignError(404, 'Character not found.')
    if not (target['is_owner'] or detail['campaign']['is_referee']):
        raise CampaignError(403, 'Only the character owner or GM can remove this assignment.')
    return detail, target


@router.get('/{campaign_id}/characters/{assignment_id}', response_class=HTMLResponse)
async def character(request: Request, campaign_id: str, assignment_id: str):
    service, awards = services(request)
    result = service.sheet(campaign_id, current_uid(request), assignment_id)
    referee = result['assignment']['can_manage']
    # Build only from the allowlisted projection; private fields never reach Jinja.
    # Only the referee sees unidentified magic items for what they are.
    sheet = build_sheet(result['spec'], request.app.state.game_data, reveal=referee)
    projected = result['spec']
    if not referee:
        from aose.engine.identify import disguise
        projected, _ = disguise(projected, request.app.state.game_data)
    if request.query_params.get('print') == '1':
        return HTMLResponse(render_print_sheet(sheet, auto_print=False, campaign_view=True,
                                              projected_spec=projected))
    readonly_html = render_print_sheet(sheet, auto_print=False, campaign_view=True,
                                      projected_spec=projected)
    unidentified = (awards.unidentified(campaign_id, current_uid(request), assignment_id)
                    if referee else [])
    for item in unidentified:   # one single-use operation per Identify form
        item['operation_id'] = uuid.uuid4().hex
    return render(request, 'campaigns/character', {'campaign_id': campaign_id,
        'character': result['character'], 'assignment_id': assignment_id,
        'sheet_html': readonly_html, 'is_referee': referee, 'unidentified': unidentified})


@router.post('/{campaign_id}/characters/{assignment_id}/identify')
async def identify(request: Request, campaign_id: str, assignment_id: str):
    _, awards = services(request)
    form = await request.form()
    result = awards.identify(campaign_id, current_uid(request), assignment_id,
        str(form.get('instance_id', '')), integer(form.get('revision'), 'Revision', minimum=1),
        str(form.get('operation_id', '')), reason=str(form.get('reason', '')))
    return redirect('/campaigns/receipts/' + result['id'])


@router.post('/{campaign_id}/characters/{assignment_id}/hp')
async def health(request: Request, campaign_id: str, assignment_id: str):
    _, awards = services(request)
    form = await request.form()
    result = awards.health(campaign_id, current_uid(request), assignment_id,
        str(form.get('action', '')), integer(form.get('amount'), 'HP'),
        integer(form.get('revision'), 'Revision', minimum=1), str(form.get('operation_id', '')),
        reason=str(form.get('reason', '')))
    return redirect('/campaigns/receipts/' + result['id'])


@router.post('/{campaign_id}/members/{member_id}/remove')
async def remove_member(request: Request, campaign_id: str, member_id: str):
    service, _ = services(request)
    service.remove_member(campaign_id, current_uid(request), member_id)
    return redirect('/campaigns/' + campaign_id)


@router.post('/{campaign_id}/leave')
async def leave(request: Request, campaign_id: str):
    service, _ = services(request)
    service.detail(campaign_id, current_uid(request))
    form = await request.form()
    if form.get('confirm_exit') != 'yes':
        raise CampaignError(400, 'Confirm this danger action before leaving the campaign.')
    service.leave(campaign_id, current_uid(request))
    return redirect('/campaigns')


@router.get('/{campaign_id}/leave', response_class=HTMLResponse)
async def leave_confirmation(request: Request, campaign_id: str):
    detail = _roster(request, campaign_id)
    return render(request, 'campaigns/leave', {'campaign': detail['campaign'],
        'character': None, 'action': f'/campaigns/{campaign_id}/leave'})


_LOCAL_NEXT = re.compile(r'^/character/[A-Za-z0-9_-]{1,128}$')


@router.post('/{campaign_id}/name')
async def rename(request: Request, campaign_id: str):
    form = await request.form()
    service, _ = services(request)
    service.rename(campaign_id, current_uid(request), str(form.get('name', '')))
    target = str(form.get('next', ''))
    return redirect(target if _LOCAL_NEXT.fullmatch(target) else '/campaigns/' + campaign_id)


@router.post('/{campaign_id}/archive')
async def archive(request: Request, campaign_id: str):
    service, _ = services(request)
    service.archive(campaign_id, current_uid(request))
    return redirect('/campaigns/' + campaign_id)


@router.post('/{campaign_id}/nominations')
async def nominate(request: Request, campaign_id: str):
    service, _ = services(request)
    form = await request.form()
    service.nominate(campaign_id, current_uid(request), str(form.get('member_id', '')))
    return redirect('/campaigns/' + campaign_id)


@router.post('/{campaign_id}/nominations/{nomination_id}/{decision}')
async def respond_nomination(request: Request, campaign_id: str, nomination_id: str, decision: str):
    service, _ = services(request)
    if decision == 'cancel':
        service.cancel_nomination(campaign_id, current_uid(request), nomination_id)
    elif decision in ('accept', 'decline'):
        service.respond_nomination(campaign_id, current_uid(request), nomination_id, decision == 'accept')
    else:
        raise HTTPException(404)
    return redirect('/campaigns/' + campaign_id)


@router.get('/{campaign_id}/activity', response_class=HTMLResponse)
async def activity(request: Request, campaign_id: str):
    service, awards = services(request)
    campaign = service.detail(campaign_id, current_uid(request))['campaign']
    return render(request, 'campaigns/activity', {'campaign': campaign,
        'entries': awards.history(campaign_id, current_uid(request)), 'personal': False})


def _award_context(request, campaign_id, selected=None):
    detail = _roster(request, campaign_id)
    if not detail['campaign']['is_referee']:
        raise CampaignError(403, 'Only the referee can grant awards.')
    if detail['campaign']['status'] != 'active':
        raise CampaignError(409, 'This campaign is archived.')
    rows = detail['assignments']
    if selected is not None:
        if len(selected) != len(set(selected)) or not selected:
            raise CampaignError(400, 'Select each recipient once.')
        ids = {r['id'] for r in rows}
        if not set(selected) <= ids:
            raise CampaignError(404, 'Character not found')
        rows = [r for r in rows if r['id'] in selected]
    data = request.app.state.game_data
    # Picker rows only: the page needs ids and labels, not whole catalog entries.
    return {'campaign': detail['campaign'], 'recipients': rows,
            'items': [{'id': i.id, 'name': i.name, 'bundle_count': getattr(i, 'bundle_count', 1)}
                      for i in sorted((i for i in data.items.values()
                                       if not isinstance(i, (Animal, Vehicle, MagicItem))), key=lambda i: i.name)],
            'magic_items': [{'id': i.id, 'name': i.name} for i in sorted(
                (i for i in data.items.values() if isinstance(i, MagicItem)), key=lambda i: i.name)],
            'enchantments': [{'id': i.id, 'name_template': i.name_template}
                             for i in sorted(data.enchantments.values(), key=lambda i: i.id)],
            'spells': [{'id': i.id, 'name': i.name} for i in sorted(data.spells.values(), key=lambda i: i.name)]}


@router.get('/{campaign_id}/awards/new', response_class=HTMLResponse)
async def award_new(request: Request, campaign_id: str):
    return render(request, 'campaigns/award_select', _award_context(request, campaign_id))


@router.post('/{campaign_id}/awards/allocate', response_class=HTMLResponse)
async def award_allocate(request: Request, campaign_id: str):
    form = await request.form()
    return render(request, 'campaigns/award_allocate',
                  _award_context(request, campaign_id, form.getlist('recipient')))


def _allocations(request, form, rows):
    count = len(rows)
    mode = str(form.get('xp_mode', 'each'))
    if mode not in ('each', 'party', 'individual'):
        raise CampaignError(400, 'Choose an XP allocation mode.')
    base = integer(form.get('xp_amount'), 'Base XP')
    xp = {}
    for row in rows:
        aid = row['id']
        xp[aid] = (integer(form.get('xp_' + aid), row['name'] + ' XP') if mode == 'individual'
                   else base if mode == 'each' else base // count + integer(
                       form.get('xp_extra_' + aid), row['name'] + ' remainder'))
    if mode == 'party' and sum(xp.values()) != base:
        raise CampaignError(400, f'Assign all {base % count} remaining XP using the remainder fields.')
    coin_mode = str(form.get('coin_mode', 'each'))
    if coin_mode not in ('each', 'pool'):
        raise CampaignError(400, 'Choose a coin allocation mode.')
    coins = {r['id']: {} for r in rows}
    for denom in DENOMS:
        amount = integer(form.get('coin_' + denom), denom.upper())
        for row in rows:
            coins[row['id']][denom] = (amount if coin_mode == 'each' else amount // count + integer(
                form.get(f'coin_extra_{denom}_{row["id"]}'), denom.upper() + ' remainder'))
        if coin_mode == 'pool' and sum(c[denom] for c in coins.values()) != amount:
            raise CampaignError(400, f'Assign all {amount % count} remaining {denom.upper()} coins.')
    allocations = []
    fields = ('kind', 'catalog_id', 'quantity', 'unit', 'base_id', 'enchantment_id', 'source_kind',
              'caster_type', 'spell_ids', 'name', 'language', 'value', 'label', 'text',
              'appearance', 'identified')
    for row in rows:
        aid = row['id']
        values = {field: form.getlist(f'grant_{aid}_{field}') for field in fields}
        grants = []
        for index, kind in enumerate(values['kind']):
            if not kind:
                continue
            grant = {field: str(entries[index]) if index < len(entries) else ''
                     for field, entries in values.items()}
            quantity = integer(grant['quantity'] or '1', 'Quantity', minimum=1, maximum=1000)
            if kind in ('item', 'container', 'magic_item'):
                grant = {'kind': kind, 'catalog_id': grant['catalog_id'], 'quantity': quantity}
                if kind == 'item':
                    grant['bundles'] = (index < len(values['unit']) and values['unit'][index] == 'bundles')
            elif kind == 'enchanted':
                grant = {'kind': kind, 'base_id': grant['base_id'],
                         'enchantment_id': grant['enchantment_id'], 'quantity': quantity}
            elif kind == 'spell_source':
                grant = {'kind': kind, 'source_kind': grant['source_kind'], 'caster_type': grant['caster_type'],
                         'spell_ids': [s.strip() for s in grant['spell_ids'].split(',') if s.strip()],
                         'name': grant['name'], 'language': grant['language'], 'quantity': quantity}
            elif kind in ('gem', 'jewellery'):
                grant = {'kind': kind, 'value': integer(grant['value'], 'Value', minimum=1),
                         'label': grant['label'], 'quantity': quantity}
            elif kind == 'possession':
                grant = {'kind': kind, 'text': grant['text'], 'quantity': quantity}
            else:
                raise CampaignError(400, 'Unknown grant type.')
            if kind in ('item', 'magic_item', 'enchanted'):
                # Magic arrives unidentified unless the referee chose "Identified".
                identified = values['identified'][index] if index < len(values['identified']) else ''
                appearance = values['appearance'][index] if index < len(values['appearance']) else ''
                grant['identified'] = str(identified) == '1'
                grant['appearance'] = str(appearance)
            grants.append(grant)
        allocations.append({'assignment_id': aid, 'xp': xp[aid], 'coins': coins[aid], 'grants': grants})
    return allocations


@router.post('/{campaign_id}/awards/preview')
async def award_preview(request: Request, campaign_id: str):
    form = await request.form()
    context = _award_context(request, campaign_id, form.getlist('recipient'))
    allocations = _allocations(request, form, context['recipients'])
    _, awards = services(request)
    result = awards.preview(campaign_id, current_uid(request), allocations,
                            str(form.get('session_label', '')), str(form.get('reason', '')))
    return redirect(f'/campaigns/{campaign_id}/awards/' + result['id'])


@router.get('/{campaign_id}/awards/{operation_id}', response_class=HTMLResponse)
async def preview(request: Request, campaign_id: str, operation_id: str):
    _, awards = services(request)
    result = awards.get_preview(campaign_id, current_uid(request), operation_id)
    return render(request, 'campaigns/preview', {'preview': result})


@router.post('/{campaign_id}/awards/{operation_id}/confirm')
async def confirm(request: Request, campaign_id: str, operation_id: str):
    _, awards = services(request)
    result = awards.confirm(campaign_id, current_uid(request), operation_id)
    return redirect('/campaigns/receipts/' + result['id'])


@router.post('/{campaign_id}/awards/{operation_id}/reverse')
async def reverse(request: Request, campaign_id: str, operation_id: str):
    _, awards = services(request)
    form = await request.form()
    result = awards.reverse(campaign_id, current_uid(request), operation_id,
                            str(form.get('reversal_id', '')))
    return redirect('/campaigns/receipts/' + result['id'])
