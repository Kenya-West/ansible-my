"""What the tiers of the inventory become in a bot.

Run: python3 -m unittest discover -s roles/configure_remnawave_tgbot_bedolaga/tests -v
"""
import copy
from pathlib import Path
import sys
import unittest

from ansible.errors import AnsibleFilterError
import yaml

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'filter_plugins'))
import bedolaga_tiers  # noqa: E402

MANAGED = 'MANAGED_BY:ANSIBLE'
PLAN = {'name': 'standard', 'traffic_gb': 100, 'devices': 3, 'prices': {30: 199, '90': '499.50'}}
TIERS = [{'name': 'pro', 'level': 13, 'title': 'Pro', 'description': 'Premium', 'plans': [PLAN]},
         {'name': 'basic', 'level': 11, 'title': 'Basic', 'description': 'Essential', 'plans': [PLAN]},
         {'name': 'plus', 'level': 12, 'title': 'Plus'}]
TRIAL = {'tier': 'basic', 'duration_days': 14, 'traffic_gb': 15, 'devices': 2}


def squad(tag, **changes):
    return dict({'uuid': 'uuid-' + tag, 'name': tag, 'tags': [MANAGED, 'TIER:' + tag], 'inbounds': ['x']}, **changes)


SQUADS = [squad('BASIC'), squad('PLUS'), squad('PRO')]
RU = [squad(name + ':REVERSE_RU') for name in ('BASIC', 'PLUS', 'PRO')]


class TiersTest(unittest.TestCase):
    def sell(self, tiers=TIERS, squads=SQUADS, state=None, **options):
        options.setdefault('primary_tags', [MANAGED])
        before = copy.deepcopy([tiers, squads, state])
        result = bedolaga_tiers.bedolaga_sell_tiers(state or {}, tiers, squads, **options)
        self.assertEqual(before, [tiers, squads, state])
        for tariff in result['state'].get('tariffs', []):
            if 'traffic_limit_gb' in tariff:
                self.assertTrue(tariff['allowed_squads'])
        return result

    def one(self, squads=SQUADS, **plan):
        return self.sell([dict(TIERS[1], plans=[dict(PLAN, **plan)])], squads)['state']['tariffs']

    def refuse(self, message, *args, **kwargs):
        with self.assertRaisesRegex(AnsibleFilterError, message):
            self.sell(*args, **kwargs)

    def test_a_plan_becomes_a_tariff(self):
        tariffs = self.sell()['state']['tariffs']
        self.assertEqual([(t['name'], t['tier_level'], t['display_order']) for t in tariffs],
                         [('Basic', 1, 1), ('Pro', 3, 2)])
        self.assertEqual(tariffs[0], {
            'name': 'Basic', 'description': 'Essential', 'state': 'enabled', 'tier_level': 1, 'display_order': 1,
            'allowed_squads': ['uuid-BASIC'], 'period_prices': {30: 19900, 90: 49950}, 'traffic_limit_gb': 100,
            'device_limit': 3, 'max_device_limit': 3, 'is_highlighted': False, 'allow_traffic_topup': False,
            'traffic_topup_enabled': False, 'traffic_topup_packages': {}, 'max_topup_traffic_gb': 0,
            'clear': ['highlight_period_days', 'traffic_reset_mode']})

    def test_nothing_is_sold_without_plans(self):
        state = {'tariffs': [{'name': 'Own'}]}
        tiers = [dict(tier, plans=[]) for tier in TIERS]
        self.assertEqual(self.sell(tiers, [], state, trial=TRIAL), {'state': state, 'report': []})
        self.assertFalse(bedolaga_tiers.bedolaga_tiers_sold(tiers))

    def test_the_inventory_can_be_sold(self):
        shipped = yaml.safe_load((REPO / 'inventory/group_vars/all/0_defaults/tiers.yaml').read_text())
        self.assertIn(shipped['vpn_trial']['tier'], [tier['name'] for tier in shipped['vpn_tiers']])
        self.assertIn('plan_title', shipped['vpn_tiers_reverse'])
        squads = SQUADS + RU + [squad('ULTRA'), squad('ULTRA:REVERSE_RU')]
        self.sell(shipped['vpn_tiers'], squads, trial=shipped['vpn_trial'], reverse=shipped['vpn_tiers_reverse'])

    def test_addons(self):
        tariff, = self.one(extra_devices={'price': 50, 'max': 10}, extra_traffic={'packages': {50: 99}, 'max_gb': 500},
                           best_period=90, traffic_reset='never', highlighted=True)
        self.assertEqual((tariff['device_price_kopeks'], tariff['max_device_limit']), (5000, 10))
        self.assertEqual((tariff['traffic_topup_packages'], tariff['max_topup_traffic_gb']), ({'50': 9900}, 600))
        self.assertTrue(tariff['allow_traffic_topup'] and tariff['traffic_topup_enabled'] and tariff['is_highlighted'])
        self.assertEqual((tariff['highlight_period_days'], tariff['traffic_reset_mode']), (90, 'NO_RESET'))
        self.assertEqual(tariff['clear'], [])

    def test_reverse_lines_come_from_the_panel(self):
        self.assertEqual([t['name'] for t in self.sell(squads=SQUADS + RU)['state']['tariffs']],
                         ['Basic', 'Pro', 'Basic Reverse RU', 'Pro Reverse RU'])
        self.assertEqual(len(self.sell(squads=SQUADS + RU, reverse={'enabled': False})['state']['tariffs']), 2)
        self.assertEqual(len(self.one(SQUADS + RU, reverse=False)), 1)
        base, line = self.one(SQUADS + RU, reverse={'prices': {30: 399}, 'title': '{title} for {code}'})
        self.assertEqual((line['name'], line['period_prices'], line['allowed_squads'], line['device_limit']),
                         ('Basic for RU', {30: 39900}, ['uuid-BASIC:REVERSE_RU'], 3))
        self.assertEqual(base['period_prices'][30], 19900)

    def test_a_plan_for_all_lines(self):
        everything = {'name': 'all', 'title': 'Basic All', 'lines': 'all', 'traffic_gb': 500, 'devices': 5,
                      'prices': {30: 299}, 'renamed_from': 'Basic Full'}
        tiers = [dict(TIERS[1], plans=[everything, PLAN])]
        tariffs = self.sell(tiers, SQUADS + RU)['state']['tariffs']
        self.assertEqual([(t['name'], t['traffic_limit_gb'], t['device_limit'], len(t['allowed_squads'])) for t in tariffs],
                         [('Basic', 100, 3, 1), ('Basic Reverse RU', 100, 3, 1), ('Basic All', 500, 5, 2)])
        self.assertEqual(tariffs[2]['allowed_squads'], ['uuid-BASIC', 'uuid-BASIC:REVERSE_RU'])
        # A new country joins by itself.
        wider = self.sell(tiers, SQUADS + RU + [squad('BASIC:REVERSE_IR')])['state']['tariffs']
        self.assertEqual([len(t['allowed_squads']) for t in wider], [1, 1, 1, 3])
        bot = [{'id': 9, 'name': 'Basic Full', 'is_active': True, 'allowed_squads': ['uuid-BASIC']}]
        self.assertEqual(self.sell(tiers, SQUADS + RU, tariffs=bot)['state']['tariffs'][2]['id'], 9)
        for result in (self.sell(tiers), self.sell(tiers, SQUADS + RU, reverse={'enabled': False})):
            self.assertEqual([t['name'] for t in result['state']['tariffs']], ['Basic'])
            self.assertEqual(result['report'], ['Plan basic/all is not sold: it is for all lines, '
                                                'and the panel has no reverse squads'])

    def test_a_tier_without_its_squad_is_never_sold(self):
        self.refuse('no internal squad tagged TIER:PRO', squads=SQUADS[:2])
        self.refuse('tagged TIER:PRO:REVERSE_RU', squads=SQUADS + RU[:2])
        self.refuse('has no inbounds', squads=SQUADS[:2] + [squad('PRO', inbounds=[])])
        self.refuse('no internal squad', squads=SQUADS[:2] + [squad('PRO', uuid='')])
        self.refuse('no internal squad', squads=SQUADS[:2] + [squad('PRO', tags=['TIER:PRO'])])
        self.refuse('two internal squads tagged', squads=SQUADS + [squad('PRO')])

    def test_trial(self):
        trial = self.sell(trial=TRIAL)['state']['tariffs'][-1]
        self.assertEqual((trial['name'], trial['state'], trial['is_trial'], trial['allowed_squads']),
                         ('Trial', 'disabled', True, ['uuid-BASIC']))
        self.assertEqual((trial['trial_duration_days'], trial['traffic_limit_gb'], trial['device_limit']), (14, 15, 2))
        self.refuse('no tier of vpn_tiers', trial=dict(TRIAL, tier='gold'))
        self.refuse('unknown keys days', trial=dict(TRIAL, days=3))

    def test_rename(self):
        tiers = [dict(TIERS[1], plans=[dict(PLAN, title='Start', renamed_from='Basic')])]
        bot = [{'id': 4, 'name': 'Basic', 'is_active': True, 'allowed_squads': ['uuid-BASIC']},
               {'id': 5, 'name': 'Basic Reverse RU', 'is_active': True, 'allowed_squads': ['uuid-BASIC:REVERSE_RU']}]
        result = self.sell(tiers, SQUADS + RU, tariffs=bot)
        self.assertEqual([(t['id'], t['name']) for t in result['state']['tariffs']],
                         [(4, 'Start'), (5, 'Start Reverse RU')])
        self.assertEqual(result['report'], [])
        done = [dict(t, name=t['name'].replace('Basic', 'Start')) for t in bot]
        self.assertNotIn('id', self.sell(tiers, SQUADS + RU, tariffs=done)['state']['tariffs'][0])

    def test_tariffs_outside_the_plans(self):
        bot = [{'id': 1, 'name': bedolaga_tiers.DEFAULT_TARIFF, 'is_active': True, 'allowed_squads': []},
               {'id': 2, 'name': 'Gone', 'is_active': True, 'allowed_squads': ['uuid-PLUS']},
               {'id': 3, 'name': 'Handmade', 'is_active': True, 'allowed_squads': ['uuid-PLUS', 'other']},
               {'id': 4, 'name': 'Off', 'is_active': False, 'allowed_squads': []},
               {'id': 5, 'name': 'Open', 'is_active': True, 'allowed_squads': []},
               {'id': 6, 'name': 'Declared', 'is_active': True, 'allowed_squads': ['uuid-PLUS']}]
        state = {'tariffs': [{'name': 'Declared'}]}
        result = self.sell(state=state, tariffs=bot)
        self.assertEqual(result['state']['tariffs'][0],
                         {'id': 1, 'name': bedolaga_tiers.DEFAULT_TARIFF, 'state': 'disabled'})
        self.assertEqual(len(result['report']), 3)
        self.assertIn('Gone sells tier squads, but no plan declares it; it is left as it is', result['report'])
        disabled = self.sell(state=state, tariffs=bot, stale='disable')['state']['tariffs']
        self.assertEqual([t['id'] for t in disabled if 'id' in t], [1, 2])
        self.refuse('report or disable', stale='delete')
        kept = [dict(bot[0], allowed_squads=['other'])]
        self.assertEqual(self.sell(tariffs=kept)['report'], [])

    def test_the_state_of_a_bot_wins(self):
        state = {'settings': {'A': 1}, 'tariffs': [
            {'name': 'Basic', 'promo_groups': ['Friends'], 'traffic_reset_mode': 'DAY'}, {'name': 'Own'}],
            'servers': [{'squad_uuid': 'uuid-PRO', 'name': 'Fast'}, {'squad_uuid': 'mine', 'name': 'Mine'}]}
        result = self.sell(state=state)['state']
        self.assertEqual([t['name'] for t in result['tariffs']], ['Basic', 'Pro', 'Own'])
        self.assertEqual((result['tariffs'][0]['promo_groups'], result['tariffs'][0]['device_limit'],
                          result['tariffs'][0]['clear']), (['Friends'], 3, ['highlight_period_days']))
        self.assertEqual([s['name'] for s in result['servers']], ['Basic', 'Fast', 'Mine'])
        self.assertEqual(result['settings'], {'A': 1})

    def test_servers_new_to_the_bot_are_not_opened_to_everyone(self):
        servers = self.sell(servers=[{'squadUuid': 'uuid-PRO'}])['state']['servers']
        self.assertEqual([s.get('state') for s in servers], ['disabled', None])

    def test_wrong_plans(self):
        for message, plan in (
                ('unknown keys price;', {'price': 1}), ('needs prices', {'prices': None}),
                ('needs devices', {'devices': None}), ('needs traffic_gb', {'traffic_gb': None}),
                ('must map days', {'prices': {}}), ('price in rubles', {'prices': {30: '1.999'}}),
                ('price in rubles', {'prices': {30: -1}}), ('price in rubles', {'prices': {30: 'NaN'}}),
                ('whole number', {'prices': {'month': 1}}), ('at least 1', {'devices': 0}),
                ('not one of its prices', {'best_period': 60}), ('day, week, month', {'traffic_reset': 'hour'}),
                ('max above its 3', {'extra_devices': {'price': 5, 'max': 3}}),
                ('price above 0', {'extra_devices': {'price': 0, 'max': 5}}),
                ('unlimited traffic', {'traffic_gb': 0, 'extra_traffic': {'packages': {5: 1}}}),
                ('below its smallest', {'extra_traffic': {'packages': {50: 1}, 'max_gb': 10}}),
                ('must be each or all', {'lines': 'both'}), ('takes no reverse', {'lines': 'all', 'reverse': False}),
                ('unknown keys lines', {'reverse': {'lines': 'all'}}),
                ('true, false or a mapping', {'reverse': 'no'}), ('unknown keys name', {'reverse': {'name': 'x'}})):
            with self.subTest(message=message, plan=plan):
                self.refuse(message, [dict(TIERS[1], plans=[dict(PLAN, **plan)])])
        self.refuse('both titled', [dict(TIERS[1], plans=[PLAN, dict(PLAN, name='other')])])
        self.refuse('name of its own', [dict(TIERS[1], plans=[PLAN, dict(PLAN, title='Other')])])
        self.refuse(r'takes \{title\} and \{code\}', squads=SQUADS + RU, reverse={'plan_title': '{nope}'})


if __name__ == '__main__':
    unittest.main()
