"""Turn the service tiers (group_vars/all/0_defaults/tiers.yaml) into what a Bedolaga bot sells.

The tiers say what is sold and for how much; the panel's tier squads, found by
their TIER:<NAME> tags, say what a buyer gets. Everything is checked here,
before the first request that changes the bot.
"""
from __future__ import absolute_import, division, print_function

from decimal import Decimal, InvalidOperation
import re

from ansible.errors import AnsibleFilterError

__metaclass__ = type

PLAN_KEYS = ('name', 'title', 'description', 'renamed_from', 'traffic_gb', 'traffic_reset', 'devices', 'prices',
             'best_period', 'highlighted', 'extra_devices', 'extra_traffic', 'lines', 'reverse')
TRIAL_KEYS = ('tier', 'title', 'description', 'renamed_from', 'duration_days', 'traffic_gb', 'devices')
RESETS = {'day': 'DAY', 'week': 'WEEK', 'month': 'MONTH', 'never': 'NO_RESET'}
PLAN_TITLE = '{title} Reverse {code}'
ALL = 'all'  # region codes are upper case
# The tariff a bot without any creates for itself. It has no squads, which to
# the bot means every server.
DEFAULT_TARIFF = u'\u0421\u0442\u0430\u043d\u0434\u0430\u0440\u0442\u043d\u044b\u0439'
MAX_BOT_LEVEL = 10
MAX_TITLE = 255
GENERATE_SQUADS = 'Run remnawave_generate_squads.yaml for this panel first.'


def _plain(value):
    """Lazy templated containers as plain ones; deepcopy breaks on them."""
    if isinstance(value, dict):
        return dict((key, _plain(item)) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def _fail(message, *args):
    raise AnsibleFilterError(message % args if args else message)


def _int(value, where, minimum=0):
    if isinstance(value, bool) or not re.match(r'^\s*\d+\s*$', str(value)) or int(str(value)) < minimum:
        _fail('%s must be a whole number of at least %d, got %r', where, minimum, value)
    return int(str(value))


def _kopeks(value, where):
    try:
        kopeks = None if isinstance(value, bool) else Decimal(str(value).strip()) * 100
    except InvalidOperation:
        kopeks = None
    if kopeks is None or not kopeks.is_finite() or kopeks < 0 or kopeks != int(kopeks):
        _fail('%s must be a price in rubles, with at most two decimals, got %r', where, value)
    return int(kopeks)


def _prices(value, where, unit):
    if not isinstance(value, dict) or not value:
        _fail('%s must map %s to rubles, got %r', where, unit, value)
    return dict((_int(key, 'A key of %s' % where, 1), _kopeks(price, '%s[%s]' % (where, key)))
                for key, price in value.items())


def _known(item, keys, where):
    if not isinstance(item, dict):
        _fail('%s must be a mapping, got %r', where, item)
    unknown = sorted(str(key) for key in set(item) - set(keys))
    if unknown:
        _fail('%s has unknown keys %s; it takes %s', where, ', '.join(unknown), ', '.join(keys))


def _title(value, where):
    title = str(value).strip()
    if not 1 <= len(title) <= MAX_TITLE:
        _fail('The title of %s must be 1 to %d characters, got %r', where, MAX_TITLE, value)
    return title


def _format(template, title, code):
    try:
        return template.format(title=title, code=code)
    except (KeyError, IndexError, ValueError) as exc:
        _fail('The title %r of vpn_tiers_reverse or of a plan takes {title} and {code} only: %s', template, exc)


def _reverse(plan, where):
    """What a plan changes for the reverse lines; None when it is not sold to them."""
    if plan.get('lines', 'each') not in ('each', ALL):
        _fail('lines of %s must be each or all, got %r', where, plan['lines'])
    own = plan.get('reverse', True)
    if not isinstance(own, (bool, dict)):
        _fail('reverse of %s must be true, false or a mapping, got %r', where, own)
    if isinstance(own, dict):
        _known(own, [k for k in PLAN_KEYS if k not in ('name', 'lines', 'reverse')], 'reverse of %s' % where)
    if plan.get('lines') == ALL and 'reverse' in plan:
        _fail('%s is for all lines at once, so it takes no reverse', where)
    return own if isinstance(own, dict) else {} if own else None


def _tariff(plan, where):
    """The commercial terms of a plan. Every key is set or cleared, so what is
    taken out of the inventory is taken out of the bot too."""
    for key in ('traffic_gb', 'devices', 'prices'):
        if plan.get(key) is None:
            _fail('%s needs %s', where, key)
    prices = _prices(plan['prices'], 'prices of %s' % where, 'days')
    traffic = _int(plan['traffic_gb'], 'traffic_gb of %s' % where)
    devices = _int(plan['devices'], 'devices of %s' % where, 1)
    tariff = {'period_prices': prices, 'traffic_limit_gb': traffic, 'device_limit': devices,
              'is_highlighted': bool(plan.get('highlighted') or False), 'clear': []}

    best = plan.get('best_period')
    if best is None:
        tariff['clear'].append('highlight_period_days')
    else:
        best = _int(best, 'best_period of %s' % where, 1)
        if best not in prices:
            _fail('best_period of %s is %d, which is not one of its prices', where, best)
        tariff['highlight_period_days'] = best

    reset = plan.get('traffic_reset')
    if reset is None:
        tariff['clear'].append('traffic_reset_mode')
    elif reset not in RESETS:
        _fail('traffic_reset of %s must be day, week, month or never, got %r', where, reset)
    else:
        tariff['traffic_reset_mode'] = RESETS[reset]

    # Without a price of its own the cabinet asks the bot's PRICE_PER_DEVICE,
    # so only the maximum says that no device can be added.
    extra = plan.get('extra_devices')
    if extra is None:
        tariff['max_device_limit'] = devices
    else:
        _known(extra, ('price', 'max'), 'extra_devices of %s' % where)
        tariff['device_price_kopeks'] = _kopeks(extra.get('price'), 'extra_devices.price of %s' % where)
        tariff['max_device_limit'] = _int(extra.get('max'), 'extra_devices.max of %s' % where, 1)
        if tariff['max_device_limit'] <= devices or not tariff['device_price_kopeks']:
            _fail('extra_devices of %s needs a price above 0 and a max above its %d devices', where, devices)

    extra = plan.get('extra_traffic')
    tariff['allow_traffic_topup'] = tariff['traffic_topup_enabled'] = extra is not None
    if extra is None:
        tariff['traffic_topup_packages'] = {}
        tariff['max_topup_traffic_gb'] = 0
    else:
        _known(extra, ('packages', 'max_gb'), 'extra_traffic of %s' % where)
        if not traffic:
            _fail('%s has unlimited traffic, so it cannot sell extra_traffic', where)
        packages = _prices(extra.get('packages'), 'extra_traffic.packages of %s' % where, 'GB')
        tariff['traffic_topup_packages'] = dict((str(gb), price) for gb, price in packages.items())
        most = _int(extra.get('max_gb') or 0, 'extra_traffic.max_gb of %s' % where)
        if most and most < min(int(gb) for gb in packages):
            _fail('extra_traffic.max_gb of %s is below its smallest package', where)
        # The bot limits the traffic in all, with what the plan includes.
        tariff['max_topup_traffic_gb'] = traffic + most if most else 0
    return tariff


def _tier_squads(squads, primary_tags):
    """The panel's squads by tier tag, only those this inventory manages."""
    found = {}
    for squad in squads or []:
        tags = squad.get('tags') or []
        if not set(primary_tags or []).issubset(tags):
            continue
        for tag in tags:
            if str(tag).startswith('TIER:'):
                if tag in found:
                    _fail('The panel has two internal squads tagged %s: %s and %s', tag, found[tag].get('name'),
                          squad.get('name'))
                found[tag] = squad
    return found


def _overlay(generated, declared, keys):
    """Declared entries over the generated ones they share a key with; the rest is appended."""
    out, declared = [dict(item) for item in generated], [dict(item) for item in declared or []]
    for item in declared:
        match = next((g for g in out if any(item.get(k) not in (None, '') and item[k] == g.get(k) for k in keys)), None)
        if match is None:
            out.append(item)
            continue
        cleared = [k for k in match.get('clear') or [] if item.get(k) is None]
        cleared += [k for k in item.get('clear') or [] if k not in cleared]
        for key in item.get('clear') or []:
            match.pop(key, None)
        match.update(item)
        match['clear'] = cleared
    return out


def bedolaga_tiers_sold(tiers):
    """Whether any tier has a plan."""
    return any(tier.get('plans') for tier in tiers or [])


def bedolaga_sell_tiers(state, tiers, squads, primary_tags=(), reverse=None, trial=None, tariffs=(), servers=(),
                        stale='report'):
    """The declared ``state`` of a bot with the tariffs and servers of the tiers added.

    ``squads`` are the panel's internal squads, ``tariffs`` and ``servers``
    what the bot has now. Returns {state, report}.
    """
    state, tiers, reverse, trial = _plain(state or {}), _plain(tiers or []), _plain(reverse or {}), _plain(trial or {})
    squads, tariffs, servers = _plain(squads or []), _plain(tariffs or []), _plain(servers or [])
    if stale not in ('report', 'disable'):
        _fail('vpn_server_remnawave_tgbot_bedolaga_stale_tariffs must be report or disable, got %r', stale)
    if not bedolaga_tiers_sold(tiers):
        return {'state': state, 'report': []}

    tier_squads = _tier_squads(squads, primary_tags)
    levels = sorted(set(_int(tier.get('level'), 'The level of tier %s' % tier.get('name'), 1) for tier in tiers))
    ordered = sorted(tiers, key=lambda tier: int(tier['level']))
    plan_title = str(reverse.get('plan_title') or PLAN_TITLE)
    codes, report = [], []
    if reverse.get('enabled', True):
        codes = sorted(set(m.group(1) for m in (re.match(r'^TIER:[^:]+:REVERSE_(.+)$', t) for t in tier_squads) if m))

    used, sold, titles = {}, [], {}

    def squad_of(tier, code, where):
        tag = 'TIER:' + str(tier['name']).upper() + (':REVERSE_' + code if code else '')
        squad = tier_squads.get(tag)
        # Never an empty list: to the bot it means every server.
        if not squad or not squad.get('uuid'):
            _fail('%s is sold, but the panel has no internal squad tagged %s. %s', where, tag, GENERATE_SQUADS)
        if not squad.get('inbounds'):
            _fail('%s is sold, but its internal squad %s has no inbounds. %s', where, squad.get('name'),
                  GENERATE_SQUADS)
        title = str(tier.get('title') or str(tier['name']).capitalize())
        used.setdefault(squad['uuid'], {'squad_uuid': squad['uuid'],
                                        'name': _format(plan_title, title, code) if code else title,
                                        'description': str(tier.get('description') or '')})
        return [squad['uuid']]

    def add(tariff, title, where, renamed_from):
        tariff['name'] = _title(title, where)
        if tariff['name'] in titles:
            _fail('%s and %s are both titled %r; the bot tells tariffs apart by title', titles[tariff['name']], where,
                  tariff['name'])
        titles[tariff['name']] = where
        if renamed_from and not any(t.get('name') == tariff['name'] for t in tariffs):
            old = next((t for t in tariffs if t.get('name') == str(renamed_from)), None)
            if old:
                tariff['id'] = old['id']
        sold.append(tariff)

    # The global line, every reverse line, then the plans for all of them together.
    for line in [''] + codes + [ALL]:
        for tier in ordered:
            names = set()
            for plan in tier.get('plans') or []:
                _known(plan, PLAN_KEYS, 'A plan of tier %s' % tier['name'])
                if not plan.get('name') or plan['name'] in names:
                    _fail('Every plan of tier %s needs a name of its own, got %r', tier['name'], plan.get('name'))
                names.add(plan['name'])
                where = 'Plan %s/%s' % (tier['name'], plan['name'])
                title = plan.get('title') or tier.get('title') or str(tier['name']).capitalize()
                renamed_from = plan.get('renamed_from')
                own = _reverse(plan, where)
                if (plan.get('lines') == ALL) != (line == ALL):
                    continue
                if line == ALL:
                    if not codes:
                        report.append('%s is not sold: it is for all lines, and the panel has no reverse squads' % where)
                        continue
                elif line:
                    if own is None:
                        continue
                    where = '%s (reverse %s)' % (where, line)
                    plan = dict(plan, **own)
                    # A title of its own may use {title} and {code} too.
                    if own.get('renamed_from'):
                        renamed_from = _format(str(own['renamed_from']), title, line)
                    elif renamed_from:
                        renamed_from = _format(plan_title, renamed_from, line)
                    title = _format(str(own.get('title') or plan_title), title, line)
                tariff = _tariff(plan, where)
                tariff.update(
                    description=str(plan.get('description') or tier.get('description') or ''), state='enabled',
                    tier_level=min(MAX_BOT_LEVEL, levels.index(int(tier['level'])) + 1), display_order=len(sold) + 1,
                    allowed_squads=[squad for code in ([''] + codes if line == ALL else [line])
                                    for squad in squad_of(tier, code, where)])
                add(tariff, title, where, renamed_from)

    if trial:
        _known(trial, TRIAL_KEYS, 'vpn_trial')
        tier = next((t for t in tiers if t['name'] == trial.get('tier')), None)
        if tier is None:
            _fail('vpn_trial.tier is %r, which is no tier of vpn_tiers', trial.get('tier'))
        devices = _int(trial.get('devices'), 'vpn_trial.devices', 1)
        # Disabled hides it from buyers; the bot still gives it as the trial.
        add({'description': str(trial.get('description') or tier.get('description') or ''), 'state': 'disabled',
             'is_trial': True, 'trial_duration_days': _int(trial.get('duration_days'), 'vpn_trial.duration_days', 1),
             'traffic_limit_gb': _int(trial.get('traffic_gb'), 'vpn_trial.traffic_gb'), 'device_limit': devices,
             'max_device_limit': devices, 'allow_traffic_topup': False, 'traffic_topup_enabled': False,
             'show_in_gift': False, 'tier_level': 1, 'display_order': len(sold) + 1,
             'allowed_squads': squad_of(tier, '', 'vpn_trial'), 'clear': []},
            trial.get('title') or 'Trial', 'vpn_trial', trial.get('renamed_from'))

    known = set(str(server.get('squad_uuid') or server.get('squadUuid')) for server in servers)
    for uuid, server in used.items():
        # As the bot's own sync adds them: available servers are what a tariff without squads gives.
        if uuid not in known:
            server['state'] = 'disabled'

    merged = _overlay(sold, state.get('tariffs'), ('name', 'id'))
    declared = set(t.get('name') for t in merged)
    declared_ids = set(t.get('id') for t in merged if t.get('id') is not None)
    uuids = set(squad.get('uuid') for squad in tier_squads.values())
    retired = []
    for tariff in tariffs:
        if not tariff.get('is_active') or tariff.get('name') in declared or tariff.get('id') in declared_ids:
            continue
        allowed = set(tariff.get('allowed_squads') or [])
        if not allowed:
            if tariff.get('name') == DEFAULT_TARIFF:
                retired.append(tariff)
                report.append('%s, the tariff the bot made for itself, is not sold any more: it gives every server'
                              % tariff['name'])
            else:
                report.append('%s is sold without squads, which gives every available server. Give it squads or '
                              'disable it' % tariff.get('name'))
        elif allowed <= uuids:
            if stale == 'disable':
                retired.append(tariff)
            report.append('%s sells tier squads, but no plan declares it; it is %s'
                          % (tariff.get('name'), 'disabled' if stale == 'disable' else 'left as it is'))
    # First, so that at no moment both the old and the new ones are sold.
    state['tariffs'] = [{'id': t['id'], 'name': t['name'], 'state': 'disabled'} for t in retired] + merged
    state['servers'] = _overlay(list(used.values()), state.get('servers'), ('squad_uuid', 'name'))
    return {'state': state, 'report': report}


class FilterModule(object):
    def filters(self):
        return {'bedolaga_sell_tiers': bedolaga_sell_tiers, 'bedolaga_tiers_sold': bedolaga_tiers_sold}
