# SPDX-License-Identifier: MIT
"""Plan what a NetBox inventory misses, and read static INI inventories.

`setup_netbox_plan` compares the objects NetBox has with the ones the project
needs and returns the missing ones only: nothing it returns changes a record
that exists, except tags and connection variables added to a virtual machine.
`setup_netbox_import_hosts` turns `ansible-inventory --list --export` of static
inventories into the hosts `setup_netbox_plan` takes.
"""

import ipaddress
import re

from collections.abc import Mapping

from ansible.errors import AnsibleFilterError

_VPS_NAME = re.compile(r"^([a-z0-9]+)-([a-z]{2})-[0-9]+$")
# The host variables the NetBox inventory reads from local_context_data.ansible.
CONNECTION_KEYS = (
    "ansible_host", "ansible_port", "ansible_connection", "ansible_become", "ansible_become_exe",
)
# Set for every host by group_vars, so not worth a warning when an INI has them.
_COVERED_GROUP_KEYS = {
    "ansible_user", "ansible_become", "ansible_become_method", "ansible_become_pass",
}
# `web` is computed by the NetBox inventory for the members of these groups.
_COMPUTED = {"web": {"vpn_node", "web_private"}}
_OPT_IN_GROUP = "opt_in_skipped"


def slugify(value):
    return re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", str(value).lower()))


def _ipv4(value):
    """The bare IPv4 address in value, or ''."""
    try:
        return str(ipaddress.IPv4Interface(str(value or "").strip()).ip)
    except ValueError:
        return ""


def _by(items, key):
    return {item[key]: item for item in items}


class _Plan:
    def __init__(self, state, options):
        self.state = state
        self.opt = options
        self.tag_slugs = {t["name"]: t["slug"] for t in state["tags"]}
        self.regions = _by(state["regions"], "slug")
        self.sites = list(state["sites"])
        self.clusters = list(state["clusters"])
        self.roles = {r["slug"] for r in state["roles"]}
        self.cluster_types = {c["slug"] for c in state["cluster_types"]}
        self.vms = _by(state["virtual_machines"], "name")
        self.addresses = {}
        for ip in state["ip_addresses"]:
            owner = (ip.get("assigned_object") or {}).get("virtual_machine") or {}
            self.addresses[_ipv4(ip["address"])] = owner.get("name", "")
        self.out = {k: [] for k in (
            "tags", "regions", "roles", "cluster_types", "clusters", "sites",
            "hosts", "updates", "addresses", "unchanged", "problems")}

    # Objects a host needs, created once.

    def tag(self, name):
        if name in self.tag_slugs:
            return self.tag_slugs[name]
        prefix, _, value = name.partition(":")
        slug = slugify(name)
        self.tag_slugs[name] = slug
        self.out["tags"].append({
            "name": name, "slug": slug,
            "color": self.opt["tag_colors"].get(name, self.opt["tag_colors"].get(prefix, "9e9e9e")),
            "description": self._tag_description(name, prefix, value),
        })
        return slug

    def _tag_description(self, name, prefix, value):
        if prefix == "env":
            return "Ansible inventory: " + value
        if prefix == "group":
            return "Ansible inventory group" + (", one environment" if "@" in value else "")
        if prefix == "country":
            return self.opt["countries"].get(value, "")
        if prefix == "region":
            return self._title(value)
        return self.opt["tag_descriptions"].get(name, "")

    @staticmethod
    def _title(slug):
        return slug.replace("-", " ").title()

    def continent(self, country):
        value = self.opt["country_continents"].get(country, "")
        if value in ("", "unknown"):
            return ""
        return self.opt["region_tag_names"].get(value, value)

    def region(self, slug, name, parent=""):
        if slug not in self.regions:
            region = {"slug": slug, "name": name, "parent": parent}
            self.regions[slug] = region
            self.out["regions"].append(region)
        return slug

    def country_region(self, country):
        # The region other sites of the country are in wins over the name.
        for site in self.sites:
            if site["slug"].endswith("-" + country) and site.get("region"):
                region = site["region"]
                return region["slug"] if isinstance(region, Mapping) else region
        continent = self.continent(country)
        if continent:
            self.region(continent, self._title(continent))
        name = self.opt["countries"].get(country, country.upper())
        return self.region(slugify(name), name, continent)

    def role(self, slug):
        if slug not in self.roles:
            self.roles.add(slug)
            self.out["roles"].append({
                "slug": slug, "name": self.opt["names"].get(slug, slug),
                "color": self.opt["role_colors"].get(slug, "607d8b")})
        return slug

    def cluster(self, name, type_slug, description):
        for cluster in self.clusters:
            if cluster["name"].lower() == name.lower():
                return cluster["name"]
        if type_slug not in self.cluster_types:
            self.cluster_types.add(type_slug)
            self.out["cluster_types"].append(
                {"slug": type_slug, "name": self.opt["names"].get(type_slug, type_slug)})
        cluster = {"name": name, "type": type_slug, "description": description}
        self.clusters.append(cluster)
        self.out["clusters"].append(cluster)
        return name

    def site(self, slug, name, description, region=""):
        for site in self.sites:
            if site["slug"] == slug or site["name"] == name:
                return site["slug"]
        site = {"slug": slug, "name": name, "description": description, "region": region}
        self.sites.append(site)
        self.out["sites"].append(site)
        return slug

    def local_place(self):
        opt = self.opt
        return {
            "role": self.role(opt["local_role"]),
            "cluster": self.cluster(opt["local_cluster"], opt["local_cluster_type"],
                                    "Own machines / control node"),
            "site": self.site(slugify(opt["local_site"]), opt["local_site"], "Own machines"),
            "comments": "Local / own machine",
        }

    def vps_place(self, name, provider, country):
        opt = self.opt
        cluster = next((c["name"] for c in self.clusters if c["name"].lower() == provider), provider)
        self.cluster(cluster, opt["vps_cluster_type"], "VPS provider " + cluster)
        slug = provider + "-" + country
        known = any(s["slug"] == slug for s in self.sites)
        site = self.site(slug, cluster + " " + country.upper(),
                         "%s datacenter, country code %s" % (cluster, country.upper()),
                         "" if known else self.country_region(country))
        return {
            "role": self.role(opt["vps_role"]), "cluster": cluster, "site": site,
            "comments": "\n".join([
                "Provider: " + cluster, "Country code: " + country.upper(),
                "Sequence number: " + name.rsplit("-", 1)[-1]]),
        }

    def structure(self):
        opt = self.opt
        for env in opt["envs"]:
            self.tag("env:" + env)
        for group in opt["groups"]:
            self.tag("group:" + group)
        for name in ("type:vps", "type:local", opt["opt_in_tag"]):
            self.tag(name)
        for value in sorted({self.continent(c) for c in opt["country_continents"]} - {""}):
            self.region(value, self._title(value))
        self.role(opt["vps_role"])
        for slug in (opt["vps_cluster_type"], opt["local_cluster_type"]):
            if slug not in self.cluster_types:
                self.cluster_types.add(slug)
                self.out["cluster_types"].append({"slug": slug, "name": opt["names"].get(slug, slug)})
        self.local_place()

    def host(self, host):
        name = host["name"]
        vm = self.vms.get(name)
        old_tags = [t["name"] for t in (vm or {}).get("tags", [])]
        old_envs = {t[4:] for t in old_tags if t.startswith("env:")}
        envs = list(host.get("envs") or self.opt["envs"])
        wanted = ["env:" + e for e in envs]

        if not (vm and host.get("keep_groups")):
            scoped = bool(old_envs - set(envs))
            for group in host.get("groups") or []:
                # group:<g> already covers every environment.
                if "group:" + group.partition("@")[0] in old_tags:
                    continue
                if scoped and "@" not in group:
                    wanted += ["group:%s@%s" % (group, e) for e in envs]
                else:
                    wanted.append("group:" + group)
            wanted += list(host.get("tags") or [])

        vps = (host.get("type") or "vps") == "vps"
        provider = str(host.get("provider") or "").lower()
        country = str(host.get("country_code") or "").lower()
        if not (vm and host.get("keep_groups")):
            if vps:
                wanted += ["provider:" + provider, "country:" + country, "type:vps"]
                if self.continent(country):
                    wanted.append("region:" + self.continent(country))
            else:
                wanted.append("type:local")
        if vm:
            # Descriptive tags of a host already there may have been set by hand.
            have = {t.partition(":")[0] for t in old_tags}
            wanted = [t for t in wanted
                      if t.partition(":")[0] not in ("provider", "country", "region", "type")
                      or t.partition(":")[0] not in have]
        new_tags = [t for t in dict.fromkeys(wanted) if t not in old_tags]

        address = _ipv4(host.get("address"))
        context = {k: v for k, v in (host.get("context") or {}).items()}
        if host.get("address") and not address:
            context.setdefault("ansible_host", str(host["address"]))

        if vm:
            old_context = vm.get("local_context_data") or {}
            old_ansible = old_context.get("ansible") or {}
            # What the record says already wins.
            missing = {} if host.get("keep_groups") else {
                k: v for k, v in context.items() if k not in old_ansible}
            if vm.get("primary_ip4"):
                missing.pop("ansible_host", None)
            if new_tags or missing:
                self.out["updates"].append({
                    "name": name, "added": new_tags + sorted(missing),
                    "tags": [self.tag(t) for t in old_tags + new_tags],
                    "context": dict(old_context, ansible=dict(old_ansible, **missing)) if missing else {}})
        else:
            place = self.vps_place(name, provider, country) if vps else self.local_place()
            self.out["hosts"].append(dict(
                place, name=name, added=new_tags, tags=[self.tag(t) for t in new_tags],
                context={"ansible": context} if context else {}))
            self.vms[name] = {"name": name}

        needs_address = address and not (vm or {}).get("primary_ip4")
        if needs_address:
            owner = self.addresses.get(address, "")
            if owner and owner != name:
                self.out["problems"].append(
                    "%s: address %s already belongs to %s" % (name, address, owner))
            self.addresses[address] = name
            env_tags = [t for t in old_tags + new_tags if t.startswith("env:")]
            self.out["addresses"].append({
                "name": name, "address": address + "/32", "tags": [self.tag(t) for t in env_tags]})
        if vm and not needs_address and name not in {u["name"] for u in self.out["updates"]}:
            self.out["unchanged"].append(name)


def netbox_plan(state, hosts, options, structure=False):
    plan = _Plan(state, options)
    for name in [n for n in {h["name"] for h in hosts}
                 if sum(v["name"] == n for v in state["virtual_machines"]) > 1]:
        plan.out["problems"].append("%s: several virtual machines have this name" % name)
    seen = set()
    for host in hosts:
        if host["name"] in seen:
            plan.out["problems"].append("%s: listed twice" % host["name"])
        seen.add(host["name"])
        if (host.get("type") or "vps") == "vps" and not (host.get("provider") and host.get("country_code")):
            raise AnsibleFilterError("%s: a VPS needs provider and country_code" % host["name"])
    if structure:
        plan.structure()
    for host in hosts:
        plan.host(host)
    out = plan.out
    out["total"] = sum(len(v) for k, v in out.items() if k not in ("problems", "unchanged"))
    return out


def _memberships(export):
    """{host: set of groups}, membership through child groups included."""
    parents, direct = {}, {}
    for group, data in export.items():
        if group == "_meta":
            continue
        for child in data.get("children", []):
            parents.setdefault(child, set()).add(group)
        for host in data.get("hosts", []):
            direct.setdefault(host, set()).add(group)
    result = {}
    for host, groups in direct.items():
        found, queue = set(), list(groups)
        while queue:
            group = queue.pop()
            if group not in found:
                found.add(group)
                queue.extend(parents.get(group, ()))
        result[host] = found - {"all", "ungrouped"}
    return result


def import_hosts(exports, country_continents, opt_in_tag="opt-in"):
    """Hosts of static inventories: exports is {environment: ansible-inventory export}.

    Returns `hosts` for netbox_plan and `notes`, what NetBox does not get.
    Values of variables are never part of the notes.
    """
    envs_of, variables, notes = {}, {}, []
    for env, export in exports.items():
        for group, data in export.items():
            left = set(data.get("vars", {})) if group != "_meta" else set()
            if group == "all":
                left -= _COVERED_GROUP_KEYS
            if left:
                notes.append("%s, group %s: variables %s stay out of NetBox; keep them in group_vars/%s/"
                             % (env, group, ", ".join(sorted(left)), group))
        hostvars = export.get("_meta", {}).get("hostvars", {})
        for host, groups in _memberships(export).items():
            envs_of.setdefault(host, {})[env] = groups
            known = variables.setdefault(host, {})
            for key, value in hostvars.get(host, {}).items():
                if key in known and known[key] != value:
                    notes.append("%s: %s differs between environments, the first one is used" % (host, key))
                known.setdefault(key, value)

    hosts = []
    for host, per_env in envs_of.items():
        envs = list(per_env)
        kept = {}
        for env, groups in per_env.items():
            kept[env] = {g for g in groups
                         if g != _OPT_IN_GROUP and not groups & _COMPUTED.get(g, set())}
        tags = []
        skipped_in = [e for e in envs if _OPT_IN_GROUP in per_env[e]]
        if len(skipped_in) == len(envs):
            tags.append(opt_in_tag)
        elif skipped_in:
            notes.append("%s: in %s in %s only; the %s tag covers every environment, so it is left out"
                         % (host, _OPT_IN_GROUP, ", ".join(skipped_in), opt_in_tag))
        groups = []
        for group in sorted(set().union(*kept.values())):
            inside = [e for e in envs if group in kept[e]]
            groups += [group] if len(inside) == len(envs) else ["%s@%s" % (group, e) for e in inside]

        context, address = {}, ""
        for key, value in variables[host].items():
            if key not in CONNECTION_KEYS or "{{" in str(value):
                notes.append("%s: %s stays out of NetBox; move it to host_vars/%s/" % (host, key, host))
            elif key == "ansible_host" and _ipv4(value):
                address = _ipv4(value)
            else:
                context[key] = str(value) if key == "ansible_port" else value
        if not address and "ansible_host" not in context and _ipv4(host):
            address = _ipv4(host)

        match = _VPS_NAME.match(host)
        vps = bool(match) and match.group(2) in country_continents
        hosts.append({
            "name": host, "envs": envs, "groups": groups, "tags": tags, "address": address,
            "context": context, "type": "vps" if vps else "local",
            "provider": match.group(1) if vps else "", "country_code": match.group(2) if vps else ""})
    return {"hosts": hosts, "notes": notes}


def _pick(item, *keys):
    return {key: item[key] for key in keys}


def _tags(slugs):
    return [{"slug": slug} for slug in slugs]


def object_requests(plan, state):
    """The bulk requests of a plan up to the virtual machines, in the order of
    their references. An object is referred to by slug or name."""
    ids = {vm["name"]: vm["id"] for vm in state["virtual_machines"]}
    regions = [dict(_pick(r, "name", "slug"), **({"parent": {"slug": r["parent"]}} if r["parent"] else {}))
               for r in plan["regions"]]
    machines = [dict(_pick(h, "name", "comments"), status="active",
                     cluster={"name": h["cluster"]}, site={"slug": h["site"]}, role={"slug": h["role"]},
                     tags=_tags(h["tags"]), **({"local_context_data": h["context"]} if h["context"] else {}))
                for h in plan["hosts"]]
    updates = [dict(id=ids[u["name"]], tags=_tags(u["tags"]),
                    **({"local_context_data": u["context"]} if u["context"] else {}))
               for u in plan["updates"]]
    requests = [
        ("tags", "POST", "extras/tags", [_pick(t, "name", "slug", "color", "description") for t in plan["tags"]]),
        ("regions", "POST", "dcim/regions", [r for r in regions if "parent" not in r]),
        ("regions of countries", "POST", "dcim/regions", [r for r in regions if "parent" in r]),
        ("virtual machine roles", "POST", "dcim/device-roles",
         [dict(_pick(r, "name", "slug", "color"), vm_role=True) for r in plan["roles"]]),
        ("cluster types", "POST", "virtualization/cluster-types",
         [_pick(c, "name", "slug") for c in plan["cluster_types"]]),
        ("clusters", "POST", "virtualization/clusters",
         [dict(_pick(c, "name", "description"), status="active", type={"slug": c["type"]}) for c in plan["clusters"]]),
        ("sites", "POST", "dcim/sites",
         [dict(_pick(x, "name", "slug", "description"), status="active",
               **({"region": {"slug": x["region"]}} if x["region"] else {})) for x in plan["sites"]]),
        ("virtual machines", "POST", "virtualization/virtual-machines", machines),
        ("tags and variables of virtual machines", "PATCH", "virtualization/virtual-machines", updates),
    ]
    return [dict(zip(("label", "method", "path", "body"), r)) for r in requests if r[3]]


def interface_requests(plan, state, interface):
    have = {i["virtual_machine"]["name"] for i in state["interfaces"] if i["name"] == interface}
    body = [{"virtual_machine": {"name": a["name"]}, "name": interface}
            for a in plan["addresses"] if a["name"] not in have]
    return [{"label": "interfaces", "method": "POST", "path": "virtualization/interfaces", "body": body}] if body else []


def _interfaces(state, created, interface):
    return {i["virtual_machine"]["name"]: i for i in list(state["interfaces"]) + list(created)
            if i["name"] == interface}


def address_requests(plan, state, created, interface):
    """created: the interfaces the previous request made."""
    interfaces = _interfaces(state, created, interface)
    known = {_ipv4(ip["address"]): ip["id"] for ip in state["ip_addresses"]}
    new, assign = [], []
    for item in plan["addresses"]:
        target = {"assigned_object_type": "virtualization.vminterface",
                  "assigned_object_id": interfaces[item["name"]]["id"]}
        if _ipv4(item["address"]) in known:
            assign.append(dict(target, id=known[_ipv4(item["address"])]))
        else:
            new.append(dict(target, address=item["address"], status="active", tags=_tags(item["tags"])))
    requests = [("addresses", "POST", new), ("addresses found unassigned", "PATCH", assign)]
    return [{"label": label, "method": method, "path": "ipam/ip-addresses", "body": body}
            for label, method, body in requests if body]


def primary_requests(plan, state, created, addresses, interface):
    """addresses: the address records the previous requests returned."""
    interfaces = _interfaces(state, created, interface)
    ids = {_ipv4(ip["address"]): ip["id"] for ip in addresses}
    body = [{"id": interfaces[a["name"]]["virtual_machine"]["id"], "primary_ip4": ids[_ipv4(a["address"])]}
            for a in plan["addresses"]]
    return [{"label": "primary addresses", "method": "PATCH",
             "path": "virtualization/virtual-machines", "body": body}] if body else []


class FilterModule:
    def filters(self):
        return {
            "setup_netbox_plan": netbox_plan,
            "setup_netbox_import_hosts": import_hosts,
            "setup_netbox_object_requests": object_requests,
            "setup_netbox_interface_requests": interface_requests,
            "setup_netbox_address_requests": address_requests,
            "setup_netbox_primary_requests": primary_requests,
        }
