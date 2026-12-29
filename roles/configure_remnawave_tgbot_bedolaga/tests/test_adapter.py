"""Run this repository's playbook with the installed collection and a mock bot.

Covers only what this role adds: which bots are managed, where their address and
credentials come from, and how the declared state is put together. The modules
themselves are tested in kenyawest.bedolaga.

Run: python3 -m unittest discover -s roles/configure_remnawave_tgbot_bedolaga/tests -v
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import unittest

REPO = Path(__file__).resolve().parents[3]
ROLE = REPO / 'roles/configure_remnawave_tgbot_bedolaga'
PLAYBOOK = REPO / 'playbooks/anti_censorship/server/remna_tgbot_bedolaga_configure.yaml'
GROUP_VARS = REPO / 'inventory/group_vars/vpn_server_remnawave/tgbot_bedolaga.yaml'
TARIFF = {'name': 'Own', 'period_prices': {'30': 100}}

SQUADS = [{'uuid': '11111111-1111-4111-8111-11111111111%d' % number, 'name': name, 'tags': ['MANAGED_BY:ANSIBLE', tag],
           'inbounds': [{'uuid': 'x', 'tag': 'VLESS'}], 'info': {'membersCount': 0}}
          for number, (name, tag) in enumerate([('Basic', 'TIER:BASIC'), ('Basic-Reverse-RU', 'TIER:BASIC:REVERSE_RU')])]
TIERS = [{'name': 'basic', 'level': 11, 'title': 'Basic',
          'plans': [{'name': 'standard', 'traffic_gb': 100, 'devices': 3, 'prices': {'30': 199}}]}]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        self.server.log.append((self.command, self.path, self.headers.get('X-API-Key')))
        if self.path == '/api/internal-squads':
            answer = {'response': {'total': len(SQUADS), 'internalSquads': SQUADS}}
        elif self.path.endswith('/auth/telegram'):
            answer = {'access_token': 'PRIVATE-TOKEN', 'expires_in': 900}
        else:
            answer = {'items': [], 'tariffs': [], 'total': 0}
        body = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.api = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.api.log = []
        threading.Thread(target=self.api.serve_forever, daemon=True).start()
        self.addCleanup(self.api.server_close)
        self.addCleanup(self.api.shutdown)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    @staticmethod
    def bot(name, **changes):
        return dict({'name': name, 'bot_token': '1:PRIVATE-%s' % name, 'admin_ids': [42, 43], 'web_api_enabled': True,
                     'web_api_default_token': 'PRIVATE-KEY-%s' % name}, **changes)

    def play(self, bots, *args, cabinets=1, **server):
        server = dict({
            'ansible_host': '192.0.2.1',  # nothing may connect to the server itself
            'path_to_internal_services_predefined_full': 'internal',
            'domains_keys': {'remnawave_tgbot_bedolaga': 'bot.invalid'},
            'vpn_server_remnawave_panel_url': 'http://127.0.0.1:%d' % self.api.server_port,
            'vpn_server_remnawave_api_token': 'PRIVATE-PANEL', 'vpn_tiers': [],
            'vpn_server_remnawave_tgbot_bedolaga_settings_global': {'service_name_prefix': 'bot'},
            'vpn_server_remnawave_tgbot_bedolaga_settings': bots,
            'vpn_server_remnawave_tgbot_bedolaga_cabinet_settings': [{'domain': 'account.invalid'}] * cabinets,
            'configure_remnawave_tgbot_bedolaga_url': 'http://127.0.0.1:%d/{{ %s }}' % (
                self.api.server_port, 'vpn_server_remnawave_tgbot_bedolaga_instance_internal_path')}, **server)
        inventory = self.root / 'inventory.json'
        inventory.write_text(json.dumps(
            {'all': {'children': {'vpn_server_remnawave': {'hosts': {'panel-1': server}}}}}))
        done = subprocess.run(
            ['ansible-playbook', '-i', str(inventory), '-e', '@%s' % GROUP_VARS, str(PLAYBOOK), '--check', *args],
            cwd=REPO, env=dict(os.environ, ANSIBLE_NOCOLOR='1', ANSIBLE_LOG_PATH=str(self.root / 'ansible.log')),
            stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=120)
        output = done.stdout + done.stderr
        self.assertNotIn('PRIVATE', output)
        return done.returncode, output

    def test_each_bot_uses_its_own_address_key_and_state(self):
        code, output = self.play(
            [self.bot('one', state={'tariffs': [TARIFF]}), self.bot('two')], '--diff', cabinets=1,
            vpn_server_remnawave_tgbot_bedolaga_state={
                'servers': [{'squad_uuid': '11111111-1111-4111-8111-111111111111', 'name': 'Germany'}],
                'tariffs': [dict(TARIFF, name='Shared')]},
            # `two` has no cabinet, and tariffs are only in the cabinet API.
        )
        self.assertNotEqual(code, 0, output)
        self.assertIn('after: tariff Own', output)
        first = [entry for entry in self.api.log if entry[1].startswith('/internal/bot-0/')]
        second = [entry for entry in self.api.log if entry[1].startswith('/internal/bot-1/')]
        self.assertEqual(len(first) + len(second), len(self.api.log))
        self.assertEqual([e[1] for e in first if e[0] == 'POST'], ['/internal/bot-0/cabinet/auth/telegram'])
        self.assertEqual([e[0] for e in second], ['GET'] * len(second))
        self.assertIn('PRIVATE-KEY-one', [e[2] for e in first])
        self.assertIn('PRIVATE-KEY-two', [e[2] for e in second])
        # The list of the bot replaced the shared one.
        self.assertNotIn('Shared', output.split('for two')[0])

    def test_skipped_bots(self):
        state = {'tariffs': [TARIFF]}
        code, output = self.play([
            self.bot('empty'), self.bot('new', bot_token='<123456789:ABC>', state=state),
            self.bot('off', web_api_enabled=False, state=state)], cabinets=3)
        self.assertEqual(code, 0, output)
        self.assertIn('empty is skipped: nothing is declared for it', output)
        self.assertIn('new is skipped: its bot_token is not set', output)
        self.assertIn('off is skipped: web_api_enabled is off', output)
        self.assertEqual(self.api.log, [])

    def test_wrong_declarations(self):
        code, output = self.play([self.bot('one', state={'tarifs': []})])
        self.assertNotEqual(code, 0, output)
        self.assertIn('Unknown keys in the state of one: tarifs', output)
        code, output = self.play([self.bot('one', admin_ids=[], state={'tariffs': [TARIFF]})])
        self.assertNotEqual(code, 0, output)
        self.assertIn('at least one of admin_ids', output)
        self.assertEqual(self.api.log, [])

    def test_tiers_become_tariffs(self):
        code, output = self.play(
            [self.bot('one', trial_device_limit=7), self.bot('off', sell_tiers=False), self.bot('bare'),
             self.bot('old', sales_mode='classic')], '--diff', cabinets=2,
            vpn_tiers=TIERS, vpn_trial={'tier': 'basic', 'duration_days': 14, 'traffic_gb': 15, 'devices': 2})
        self.assertEqual(code, 0, output)
        for name in ('Basic', 'Basic Reverse RU', 'Trial'):
            self.assertIn('after: tariff %s\n' % name, output)
        self.assertIn('19900', output)
        self.assertRegex(output, r'device_limit"?: 7')
        self.assertIn('off does not sell the tiers: sell_tiers is off', output)
        self.assertIn('bare does not sell the tiers: no cabinet is paired with it', output)
        self.assertIn('old does not sell the tiers: sales_mode is not tariffs', output)
        self.assertEqual({e[1].split('/')[2] for e in self.api.log if e[1].startswith('/internal/')}, {'bot-0'})

    def test_a_missing_squad_stops_before_the_bot_changes(self):
        tiers = TIERS + [dict(TIERS[0], name='pro', level=13, title='Pro')]
        code, output = self.play([self.bot('one')], vpn_tiers=tiers)
        self.assertNotEqual(code, 0, output)
        self.assertIn('no internal squad tagged TIER:PRO', output)
        self.assertEqual([e[1] for e in self.api.log if e[0] == 'POST'], ['/internal/bot-0/cabinet/auth/telegram'])

    def test_every_state_variable_of_the_collection_is_known(self):
        done = subprocess.run(
            ['ansible-doc', '-t', 'role', '--json', 'kenyawest.bedolaga.bedolaga'], cwd=REPO, text=True,
            stdin=subprocess.DEVNULL, capture_output=True, timeout=60, check=True)
        options = json.loads(done.stdout)['kenyawest.bedolaga.bedolaga']['entry_points']['main']['options']
        connection = {'url', 'api_key', 'bot_token', 'admin_telegram_id', 'email', 'password', 'validate_certs',
                      'timeout', 'request_headers', 'no_log', 'update_secret', 'gather'}
        expected = {name.removeprefix('bedolaga_') for name in options} - connection
        self.assertEqual(expected, set(re.findall(r'^  - (\w+)$', (ROLE / 'vars/main.yml').read_text(), re.M)))
        self.assertEqual(expected, set(re.findall(r"crtb_state\.get\('(\w+)'\)", (ROLE / 'tasks/bot.yml').read_text())))


if __name__ == '__main__':
    unittest.main()
