"""python3 -m unittest discover -s roles/setup/common/tests"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "filter_plugins"))
from netbox_inventory import (  # noqa: E402
    address_requests, import_hosts, interface_requests, netbox_plan, object_requests, primary_requests)

OPTIONS = {
    "envs": ["production"], "groups": ["vpn_node"], "opt_in_tag": "opt-in",
    "tag_colors": {"env": "f44336", "group": "2196f3", "env:staging": "ff9800"},
    "tag_descriptions": {"opt-in": "x"}, "role_colors": {},
    "countries": {"de": "Germany", "us": "United States"},
    "country_continents": {"de": "europe", "us": "northamerica", "xx": "unknown"},
    "region_tag_names": {"northamerica": "north-america"},
    "names": {"vps": "VPS", "vps-provider": "VPS provider"},
    "vps_role": "vps", "vps_cluster_type": "vps-provider", "local_role": "workstation",
    "local_cluster": "Local", "local_cluster_type": "local", "local_site": "Home",
}
VPS = {"name": "acme-de-1", "groups": ["vpn_node"], "address": "192.0.2.1",
       "type": "vps", "provider": "acme", "country_code": "de"}


def state(**over):
    return {**{k: [] for k in ("tags", "regions", "sites", "clusters", "roles", "cluster_types",
                              "virtual_machines", "ip_addresses", "interfaces")}, **over}


def vm(*tags, **over):
    return {**{"name": "acme-de-1", "tags": [{"name": t, "slug": t} for t in tags],
               "primary_ip4": {"address": "192.0.2.1/32"}, "local_context_data": None}, **over}


def group_tags(entry):
    return [t for t in entry["added"] if t.startswith("group:")]


class PlanTest(unittest.TestCase):
    def test_structure_then_nothing(self):
        out = netbox_plan(state(), [], OPTIONS, True)
        self.assertEqual([r["slug"] for r in out["regions"]], ["europe", "north-america"])
        have = state(
            tags=out["tags"], regions=out["regions"], roles=out["roles"], sites=out["sites"],
            cluster_types=out["cluster_types"], clusters=out["clusters"])
        self.assertEqual(netbox_plan(have, [], OPTIONS, True)["total"], 0)

    def test_new_vps(self):
        out = netbox_plan(state(), [VPS], OPTIONS)
        self.assertEqual(out["sites"][0]["region"], "germany")
        self.assertEqual(out["regions"][1]["parent"], "europe")
        self.assertEqual(out["addresses"][0]["address"], "192.0.2.1/32")
        self.assertIn("region:europe", out["hosts"][0]["added"])

    def test_cluster_found_ignoring_case_and_region_of_other_site(self):
        out = netbox_plan(state(
            clusters=[{"name": "ACME"}],
            sites=[{"slug": "other-de", "name": "O", "region": {"slug": "dach"}}]), [VPS], OPTIONS)
        self.assertEqual(out["clusters"], [])
        self.assertEqual((out["sites"][0]["name"], out["sites"][0]["region"]), ("ACME DE", "dach"))

    def test_existing_host_is_left_alone(self):
        have = state(virtual_machines=[vm("env:production", "group:vpn_node", "type:vps",
                                          "provider:acme", "country:nl", "region:europe")])
        out = netbox_plan(have, [VPS], OPTIONS)
        self.assertEqual((out["total"], out["unchanged"]), (0, ["acme-de-1"]))

    def test_groups_scoped_only_when_needed(self):
        have = state(virtual_machines=[vm("env:production", "env:staging", "group:vpn_node")])
        out = netbox_plan(have, [dict(VPS, groups=["vpn_node", "web"])], OPTIONS)
        self.assertEqual(group_tags(out["updates"][0]), ["group:web@production"])

    def test_keep_groups_adds_environment_only(self):
        host = {"name": "acme-de-1", "type": "local", "groups": ["web"], "tags": ["opt-in"],
                "context": {"ansible_become": False}, "keep_groups": True}
        out = netbox_plan(state(virtual_machines=[vm("env:staging")]), [host], OPTIONS)
        self.assertEqual(out["updates"][0]["added"], ["env:production"])
        self.assertEqual(out["updates"][0]["context"], {})

    def test_existing_context_wins(self):
        have = state(virtual_machines=[vm(local_context_data={"x": 1, "ansible": {"ansible_port": "1"}})])
        out = netbox_plan(have, [dict(VPS, context={"ansible_port": "2", "ansible_become": False})], OPTIONS)
        self.assertEqual(out["updates"][0]["context"],
                         {"x": 1, "ansible": {"ansible_port": "1", "ansible_become": False}})

    def test_address_conflicts(self):
        taken = state(ip_addresses=[{"address": "192.0.2.1/32",
                                     "assigned_object": {"virtual_machine": {"name": "old"}}}])
        self.assertEqual(len(netbox_plan(taken, [VPS], OPTIONS)["problems"]), 1)
        self.assertEqual(len(netbox_plan(state(), [VPS, dict(VPS, name="b-de-2")], OPTIONS)["problems"]), 1)

    def test_interrupted_host_gets_its_address(self):
        out = netbox_plan(state(virtual_machines=[vm("env:production", primary_ip4=None)]), [VPS], OPTIONS)
        self.assertEqual(len(out["addresses"]), 1)

    def test_dns_name_goes_to_context(self):
        out = netbox_plan(state(), [{"name": "lab", "type": "local", "address": "lab.example"}], OPTIONS)
        self.assertEqual(out["hosts"][0]["context"], {"ansible": {"ansible_host": "lab.example"}})
        self.assertEqual(out["addresses"], [])


class RequestTest(unittest.TestCase):
    def test_new_host(self):
        have = state()
        plan = netbox_plan(have, [VPS], OPTIONS)
        labels = [r["label"] for r in object_requests(plan, have)]
        self.assertLess(labels.index("regions"), labels.index("regions of countries"))
        self.assertEqual(labels[-1], "virtual machines")
        self.assertEqual(len(interface_requests(plan, have, "eth0")[0]["body"]), 1)
        created = [{"id": 7, "name": "eth0", "virtual_machine": {"id": 3, "name": "acme-de-1"}}]
        address = address_requests(plan, have, created, "eth0")
        self.assertEqual((address[0]["method"], address[0]["body"][0]["assigned_object_id"]), ("POST", 7))
        primary = primary_requests(plan, have, created, [{"id": 9, "address": "192.0.2.1/32"}], "eth0")
        self.assertEqual(primary[0]["body"], [{"id": 3, "primary_ip4": 9}])

    def test_interrupted_host_reuses_what_exists(self):
        have = state(
            virtual_machines=[vm("env:production", "group:vpn_node", "type:vps", id=3, primary_ip4=None)],
            interfaces=[{"id": 7, "name": "eth0", "virtual_machine": {"id": 3, "name": "acme-de-1"}}],
            ip_addresses=[{"id": 9, "address": "192.0.2.1/32", "assigned_object": None}])
        plan = netbox_plan(have, [VPS], OPTIONS)
        self.assertEqual(interface_requests(plan, have, "eth0"), [])
        address = address_requests(plan, have, [], "eth0")
        self.assertEqual((address[0]["method"], address[0]["body"][0]["id"]), ("PATCH", 9))
        self.assertEqual(object_requests(plan, have)[-1]["method"], "PATCH")


class ImportTest(unittest.TestCase):
    def test_import(self):
        prod = {
            "_meta": {"hostvars": {"acme-de-1": {"ansible_host": "192.0.2.1", "ansible_port": 22},
                                   "lab": {"ansible_host": "192.0.2.9", "ansible_become_pass": "S3CRET"}}},
            "all": {"children": ["ungrouped", "web"], "vars": {"ansible_user": "x", "foo": "S3CRET"}},
            "vpn_node": {"hosts": ["acme-de-1"]}, "web": {"children": ["vpn_node"]},
            "analytics_server": {"hosts": ["acme-de-1"]},
            "opt_in_skipped": {"hosts": ["lab"]},
        }
        stage = {"_meta": {"hostvars": {"acme-de-1": {"ansible_host": "192.0.2.1"}}},
                 "analytics_server": {"hosts": ["acme-de-1"]}}
        out = import_hosts({"production": prod, "staging": stage}, {"de": "europe"})
        hosts = {h["name"]: h for h in out["hosts"]}
        self.assertEqual(hosts["acme-de-1"]["groups"], ["analytics_server", "vpn_node@production"])
        self.assertEqual(hosts["acme-de-1"]["envs"], ["production", "staging"])
        self.assertEqual(hosts["acme-de-1"]["context"], {"ansible_port": "22"})
        self.assertEqual((hosts["lab"]["type"], hosts["lab"]["tags"]), ("local", ["opt-in"]))
        self.assertNotIn("S3CRET", str(out))
        self.assertEqual(len(out["notes"]), 2)


if __name__ == "__main__":
    unittest.main()
