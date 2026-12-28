"""Unit tests: python3 -m unittest discover -s roles/configure_remnawave_panel_credentials/tests."""

import base64
import importlib.util
import json
from pathlib import Path
import unittest

import yaml
from ansible.errors import AnsibleFilterError

ROLE = Path(__file__).resolve().parents[1]
REPO = ROLE.parents[1]
spec = importlib.util.spec_from_file_location('crpc', ROLE / 'filter_plugins/crpc.py')
crpc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crpc)

CONSUMERS = yaml.safe_load(
    (REPO / 'inventory/group_vars/vpn_server_remnawave/api_consumers.yaml').read_text()
)['vpn_server_remnawave_api_consumers']


def jwt(claims):
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=')
    return 'eyJhbGciOiJIUzI1NiJ9.%s.sig' % body


def secret_key(**fields):
    return base64.b64encode(json.dumps(fields).encode()).decode()


def users_json(keys=(), email='old@example.com'):
    return json.dumps({'users': [{
        'username': 'kwadmin',
        'roles': [{'name': 'admin', 'organization': 'authp'}],
        'email_address': {'address': email, 'domain': email.split('@')[1]},
        'email_addresses': [{'address': email, 'domain': email.split('@')[1]}],
        'passwords': [],
        'api_keys': [{'prefix': k[:24], 'comment': c, 'payload': crpc._bcrypt_hash(k, 4)} for k, c in keys],
    }]})


KEY_A = 'A' * 72
KEY_B = 'B' * 36 + 'b' * 36


class ConsumerCatalog(unittest.TestCase):
    def test_reproduces_the_entries_that_were_hard_coded(self):
        entries = crpc.crpc_consumer_catalog(CONSUMERS)
        expected = [
            {'var': 'vpn_server_remnawave_subscription_api_token', 'kind': 'panel_token', 'name': 'subscription-page'},
            {'var': 'vpn_server_remnawave_tg_miniapp_api_token', 'kind': 'panel_token', 'name': 'tg-miniapp'},
            {'var': 'vpn_server_remnawave_tg_miniapp_x_api_key', 'kind': 'caddy_key', 'comment': 'ansible:tg-miniapp'},
            {'var': 'vpn_server_remnawave_tgbot_bedolaga_settings', 'key': 'webhook_secret_token',
             'requires': 'bot_token', 'kind': 'generated'},
            {'var': 'vpn_server_remnawave_tgbot_bedolaga_settings', 'key': 'web_api_default_token',
             'requires': 'bot_token', 'kind': 'generated'},
            {'var': 'vpn_server_remnawave_tgbot_bedolaga_settings', 'key': 'postgres_password',
             'requires': 'bot_token', 'kind': 'generated'},
            {'var': 'vpn_server_remnawave_tgbot_bedolaga_settings', 'key': 'remnawave_api_key',
             'requires': 'bot_token', 'kind': 'panel_token', 'name': 'bedolaga-{label}'},
            {'var': 'vpn_server_remnawave_tgbot_bedolaga_settings', 'key': 'remnawave_caddy_token',
             'requires': 'bot_token', 'kind': 'caddy_key', 'comment': 'ansible:bedolaga-{label}'},
            {'var': 'vpn_server_remnawave_tgbot_bedolaga_cabinet_settings', 'key': 'cabinet_jwt_secret',
             'kind': 'generated'},
            {'var': 'vpn_server_remnawave_tgbot_jolymmiels_settings', 'key': 'remnawave_api_token',
             'requires': 'bot_token', 'kind': 'panel_token', 'name': 'jolymmiels-{label}'},
            {'var': 'vpn_server_remnawave_tgbot_jolymmiels_settings', 'key': 'caddy_with_auth_api_token',
             'requires': 'bot_token', 'kind': 'caddy_key', 'comment': 'ansible:jolymmiels-{label}'},
        ]
        got = [dict((k, v) for k, v in e.items() if k not in ('generate', 'file')) for e in entries]
        self.assertCountEqual(got, expected)

    def test_a_new_bot_needs_only_an_entry(self):
        entries = crpc.crpc_consumer_catalog([{'name': 'newbot', 'settings': 'nb', 'requires': 'bot_token',
                                               'panel_token': 'api', 'caddy_key': 'key'}])
        items = crpc.crpc_pending(entries, {'nb': [{'name': 'main', 'bot_token': 'x'},
                                                   {'name': 'off', 'bot_token': '<token>'}]})
        self.assertEqual([(i['label'], i.get('name'), i.get('comment')) for i in items], [
            ('nb[main].api', 'newbot-main', None),
            ('nb[main].key', None, 'ansible:newbot-main'),
        ])

    def test_rejects_typos_and_duplicates(self):
        with self.assertRaises(AnsibleFilterError):
            crpc.crpc_consumer_catalog([{'name': 'x', 'panel_tokn': 'y'}])
        with self.assertRaises(AnsibleFilterError):
            crpc.crpc_consumer_catalog([{'name': 'x'}, {'name': 'x'}])


class Stale(unittest.TestCase):
    catalog = [{'var': 'tok_a', 'kind': 'panel_token', 'name': 'a'},
               {'var': 'tok_b', 'kind': 'panel_token', 'name': 'b'},
               {'var': 'svc', 'kind': 'service_user'}]

    def test_tokens_the_panel_does_not_list_are_replaced(self):
        values = {'tok_a': jwt({'uuid': 'u-1'}), 'tok_b': jwt({'uuid': 'u-gone'}), 'svc': 'x'}
        items = crpc.crpc_set_items(self.catalog, values, ['panel_token'])
        stale = crpc.crpc_stale_panel_tokens(items, [{'uuid': 'u-1', 'name': 'a'}])
        self.assertEqual(stale, ['tok_b'])
        pending = crpc.crpc_pending(self.catalog, values, ['panel_token'], [], stale)
        self.assertEqual([(i['label'], i['renew']) for i in pending], [('tok_b', True)])

    def test_garbage_token_is_stale(self):
        items = crpc.crpc_set_items(self.catalog, {'tok_a': 'not-a-jwt'}, ['panel_token'])
        self.assertEqual(crpc.crpc_stale_panel_tokens(items, []), ['tok_a'])

    def test_stale_never_renews_what_cannot_be_renewed(self):
        pending = crpc.crpc_pending(self.catalog, {'svc': 'x'}, ['service_user'], [], ['svc'])
        self.assertEqual(pending, [])

    def test_missing_values_are_not_marked_renew(self):
        pending = crpc.crpc_pending(self.catalog, {}, ['panel_token'])
        self.assertEqual([i['renew'] for i in pending], [False, False])

    def test_node_secret_compares_what_identifies_the_panel(self):
        panel = secret_key(caCertPem='ca', jwtPublicKey='jwt', nodeCertPem='new', nodeKeyPem='new')
        self.assertFalse(crpc.crpc_node_secret_stale(
            secret_key(caCertPem='ca', jwtPublicKey='jwt', nodeCertPem='old', nodeKeyPem='old'), panel))
        self.assertTrue(crpc.crpc_node_secret_stale(secret_key(caCertPem='other', jwtPublicKey='jwt'), panel))
        self.assertTrue(crpc.crpc_node_secret_stale('garbage', panel))


class Caddy(unittest.TestCase):
    items = [{'kind': 'caddy_key', 'label': 'a', 'comment': 'ansible:a', 'current': KEY_A},
             {'kind': 'caddy_key', 'label': 'b', 'comment': 'ansible:b', 'current': KEY_B}]

    def test_keys_the_portal_lacks(self):
        doc = users_json([(KEY_A, 'ansible:a')])
        self.assertEqual([i['label'] for i in crpc.crpc_caddy_absent_keys(doc, self.items)], ['b'])

    def test_readding_a_key_under_its_comment(self):
        # The portal holds KEY_B under its comment with another value's hash:
        # the entry is replaced, and the prefix of the dropped entry is no clash.
        doc = users_json([(KEY_A, 'ansible:a'), (KEY_B, 'ansible:b')])
        result = crpc.crpc_caddy_update(doc, keys=[{'key': KEY_B, 'comment': 'ansible:b'}])
        keys = json.loads(result['doc'])['users'][0]['api_keys']
        self.assertEqual(sorted(k['comment'] for k in keys), ['ansible:a', 'ansible:b'])
        self.assertTrue(crpc.crpc_bcrypt_verify(keys[-1]['payload'], KEY_B))

    def test_email_is_synced(self):
        result = crpc.crpc_caddy_update(users_json(), email='kw@example.com')
        admin = json.loads(result['doc'])['users'][0]
        self.assertEqual(result['reasons'], ['admin email'])
        self.assertEqual(admin['email_address'], {'address': 'kw@example.com', 'domain': 'example.com'})
        self.assertEqual(admin['email_addresses'], [{'address': 'kw@example.com', 'domain': 'example.com'}])
        self.assertEqual(crpc.crpc_caddy_admin(result['doc'])['email'], 'kw@example.com')

    def test_same_email_or_placeholder_changes_nothing(self):
        self.assertFalse(crpc.crpc_caddy_update(users_json(), email='old@example.com')['changed'])
        self.assertFalse(crpc.crpc_caddy_update(users_json(), email='<email>')['changed'])


if __name__ == '__main__':
    unittest.main()
