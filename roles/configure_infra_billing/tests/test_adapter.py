"""Run this repository's billing playbooks with the installed collection and a mock API.

Covers only what this role adds: host relations, inventory variable names and
playbook scopes. Reconciliation itself is tested in kenyawest.infra_billing.

Run: python3 -m unittest discover -s roles/configure_infra_billing/tests -v
"""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest

REPO = Path(__file__).resolve().parents[3]
PLAYBOOKS = REPO / 'playbooks/observability/server'
PROJECT = '00000000-0000-0000-0000-000000000001'
SERVICE = '00000000-0000-0000-0000-000000000002'
BILLING = {'amount': '5.00', 'currency': 'EUR', 'interval': {'every': 1, 'unit': 'month'}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = json.dumps(self.server.data[self.path.removeprefix('/api/')]).encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.api = HTTPServer(('127.0.0.1', 0), Handler)
        self.api.data = {'providers': [], 'services': [], 'projects': [{'uuid': PROJECT, 'name': 'Project'}]}
        threading.Thread(target=self.api.serve_forever, daemon=True).start()
        self.addCleanup(self.api.server_close)
        self.addCleanup(self.api.shutdown)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

        def node(server):
            return {
                'country_code_upper': 'DE',
                'host_relations': {'analytics_server': {'components': {'infra_billing': {'hosts': [{'host': server}]}}}},
                'infrastructure': {'provider': 'vendor', 'account': 'main', 'billing': BILLING},
                'infra_billing_service': {'enabled': True, 'project_uuid': PROJECT}}
        manual = {'connection': {'type': 'manual'}}
        # `local` relies on the role's default API URL, `other` owns another node.
        server = {
            'domains_keys': {'infra_billing': 'billing.invalid'}, 'infra_billing_api_token': 'PRIVATE-TOKEN',
            'infra_billing_allow_http': True,
            'infra_providers': {'vendor': {'name': 'Vendor', 'accounts': {'main': manual, 'unused': manual}}},
            'infrastructure_domains': {'example.com': {'provider': 'vendor', 'account': 'main', 'billing': BILLING}},
            'infra_billing_domain_bindings': {'example.com': {'enabled': True, 'project_uuid': PROJECT}}}
        self.inventory = {'all': {'children': {
            'analytics_server': {'hosts': {
                'billing-1': dict(server, infra_billing_api_url='http://127.0.0.1:%d' % self.api.server_port),
                'billing-2': server}},
            'general_vps_prepare': {'hosts': {'node-mine': node('billing-1'), 'node-other': node('billing-2')}}}}}

    def play(self, name, *args, limit='billing-1'):
        inventory = self.root / 'inventory.json'
        inventory.write_text(json.dumps(self.inventory))
        done = subprocess.run(
            ['ansible-playbook', '-i', str(inventory), str(PLAYBOOKS / name), '--limit', limit, *args],
            cwd=REPO, env=dict(os.environ, ANSIBLE_NOCOLOR='1', ANSIBLE_LOG_PATH=str(self.root / 'ansible.log')),
            stdin=subprocess.DEVNULL, text=True, capture_output=True, timeout=120)
        output = done.stdout + done.stderr
        self.assertNotIn('PRIVATE', output)
        return done.returncode, output

    def test_sync_exports_only_related_nodes_and_the_whole_catalog(self):
        code, output = self.play('infra_billing_sync.yaml', '--check')
        self.assertEqual(code, 0, output)
        self.assertIn('CREATE=4 UPDATE=0 SYNC=0', output)  # provider, second account, node, domain
        self.assertIn('CREATE account vendor/unused', output)
        self.assertIn('CREATE service node-mine', output)
        self.assertIn('CREATE domain example.com', output)
        self.assertNotIn('node-other', output.split('CREATE=')[1])

    def test_sync_refreshes_every_live_connector_account(self):
        self.api.data['providers'] = [{'uuid': 'p', 'name': 'Cloud', 'kind': 'hetzner',
                                       'accounts': [{'uuid': 'a', 'label': 'main', 'isEnabled': True}]}]
        code, output = self.play('infra_billing_sync.yaml', '--check')
        self.assertEqual(code, 0, output)
        self.assertIn('SYNC=1', output)
        code, output = self.play('infra_billing_sync.yaml', '--check', '-e', 'infra_billing_sync_all_accounts=false')
        self.assertEqual(code, 0, output)
        self.assertIn('SYNC=0', output)

    def test_domains_playbook_leaves_nodes_and_unused_accounts_alone(self):
        code, output = self.play('infra_billing_domains.yaml', '--check')
        self.assertEqual(code, 0, output)
        self.assertIn('CREATE=2 UPDATE=0 SYNC=0', output)
        self.assertIn('CREATE domain example.com', output)
        self.assertNotIn('service node-mine', output)

    def test_read_and_show_publish_gathered_records(self):
        for name in ('infra_billing_read.yaml', 'infra_billing_show.yaml'):
            code, output = self.play(name)
            self.assertEqual(code, 0, output)
            self.assertIn('Read providers=0 accounts=0 services=0 projects=1', output)
        self.assertIn('example.com', output)

    def test_default_api_url_comes_from_domains_keys(self):
        code, output = self.play('infra_billing_read.yaml', limit='billing-2')
        self.assertNotEqual(code, 0, output)
        self.assertIn('infra-billing request failed: GET /providers', output)

    def test_pull_updates_only_related_nodes(self):
        files = {}
        for host in ('node-mine', 'node-other'):
            files[host] = self.root / 'host_vars' / host / '0_all/3_infrastructure.yaml'
            files[host].parent.mkdir(parents=True)
            files[host].write_text('infrastructure:\n  billing:\n    amount: "5.00"\n')
        self.api.data['services'] = [
            {'uuid': SERVICE, 'name': 'node-mine', 'cost': '7.00'}, {'uuid': PROJECT, 'name': 'node-other', 'cost': '7.00'}]
        code, output = self.play('infra_billing_pull.yaml')
        self.assertEqual(code, 0, output)
        self.assertIn('"7.00"', files['node-mine'].read_text())
        self.assertIn('"5.00"', files['node-other'].read_text())


if __name__ == '__main__':
    unittest.main()
