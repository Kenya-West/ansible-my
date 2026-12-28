setup/node
==========

Adds a host to the inventory, on the controller. It was
`playbooks/ansible/node/add_host_initial.yaml` (and the `vpn/add_host_*`
playbooks) before; that playbook is now only its launcher.

Servers (`analytics_server`, `vpn_server_remnawave`, `backup_restic_server`,
`matrix_server`) are added by `setup/server`, which also writes their secrets.

What the public wizard does
---------------------------

1. Looks at what the inventory already holds: the hostnames (from
   `host_vars/` and the inventory), the addresses in use, the base domains
   (read from every `host_vars/*/0_all/1_domains.yaml`: a literal
   `domains_keys.main` and the `vpn_server_remnawave_node_base_domains` of the
   panels) and the `net-<region>-N` / `chain-<region>-N` indexes per
   deployment region (`domains_node` of the nodes).
2. Asks, through the `ansible-prompting-engine` role, for:
   - the hosting provider, the country and the index: the hostname is
     `<provider>-<country>-<index>` (`ovh-sg-2`), since `country_code` is
     derived from the hostname and `vpn_deployment_region` from
     `country_code`. A country in no region matcher is pointed out; the
     index defaults to the next free one for that country and must not
     produce a hostname that exists;
   - the IPv4 address, checked against the ones already in use;
   - the optional groups (`vpn_node`, `analytics_node`,
     `backup_restic_node` by default); `general_vps_prepare` is always
     joined, `domain_management` unless DNS is kept by hand (see
     [A domain outside Cloudflare](#a-domain-outside-cloudflare));
   - the host the new one relates to by default (`host_relations.default`
     of `1_domains.yaml`): chosen from the `analytics_server` and
     `vpn_server_remnawave` hosts (deduplicated), or typed. This is asked
     before domain selection; a `vpn_node` host selects one or more main
     and XRay base domains from that panel's catalog;
   - for a host outside `vpn_node`, the base domain of its own domain
     (`initial_configure_host_base_domain_name`, `accessto.page`): chosen
     from the base domains already in use, or typed when there is none or
     another one is wanted. A `vpn_node` host takes its base domains from
     the panel it relates to, see below;
   - for a `vpn_node` host, the exit and entry (chain) location indexes
     (the `4` of `chain-russia-4.123987465.xyz`; the default is the next
     free index of the region, and an existing one joins that round-robin
     domain) and the primary protocol of the node;
   - whether its DNS records are managed through Cloudflare
     (`dns_managed`) and, for a `vpn_node` host, whether its certificates
     use the Cloudflare DNS-01 challenge (`remna_use_dns01_cloudflare`,
     defaulting to the previous answer).
3. Renders `templates/host/0_all/` of `setup/common` and of this role and, for every group joined that has a
   directory of the same name in `templates/host/`, that directory into
   `host_vars/<hostname>/`.
4. Adds the host to the inventories the play runs with
   (`inventory_add_host` of `setup/common`):
   - NetBox: a VM in its provider's cluster and site, `eth0` with `<ip>/32` as
     primary IPv4, and the tags `env:<env>`, `group:<group>` per group,
     `provider:`, `country:`, `region:`, `type:vps`. A private host goes into
     the `Local` cluster; an SSH address that is not an IPv4 address, and its
     SSH port, are kept in `local_context_data.ansible`;
   - a static INI file: a line in the section of each group, with
     `ansible_host` and, for a private host, `ansible_port`.

Nothing is written when `host_vars/<hostname>/` already exists.

Private hosts
-------------

Use `playbooks/ansible/node/add_host_private.yaml` for a LAN device or a VPS
that will serve as a private HTTP origin. Not having a dedicated IPv4 is
neither a requirement nor proof that the controller can reach the host.
The private wizard does not configure a relay. If the node itself should
handle public TLS, Cloudflare DNS or Remnawave, use the public workflow for
an IPv4 origin. The public wizard still expects IPv4; a public IPv6-only
origin is not the same as a private HTTP origin and is not covered here.

- Enter the complete inventory hostname (`kw-ubuntu-1`, `nat-vps-1`) and
  country. The role writes `country_code` explicitly and skips provider and
  billing metadata. It sets `domains_keys.main` to `<hostname>.<suffix>` but
  creates neither DNS nor mDNS records. The default suffix, `local`, is for
  mDNS on a LAN; for a VPS use an appropriate internal suffix if you need DNS.
- The wizard adds `general_vps_prepare` and `web_private`, a child of
  `web`, and leaves out `domain_management` and `vpn_node`. Optional groups
  default to none. Select `keep_running_on_lid_close` only on laptops that
  should keep running with the lid closed. Backups and exporters are separate
  opt-ins.
- Pick an `analytics_server` as the default relation: Caddy reads its scrape
  credentials from inventory. That lookup neither connects to the server nor
  makes the new origin reachable from it. Before enabling monitoring, verify
  name resolution, routing, ports and scheme from the monitoring server.
  The direct Prometheus Caddy and node exporter targets use `domains_keys.main`,
  not the SSH endpoint.

### SSH and bootstrap

`ssh_address` is a bare IPv4 address, IPv6 address or DNS name. `ssh_port`
(default `22`) is the port the controller dials. A VPS behind NAT might use
`ssh.provider.example:22051` even though the guest still listens on `22`.
Two nodes can share the external address if their forwarded ports differ.
For a jump host, use the destination reachable from the jump host and add
`ansible_ssh_common_args: '-o ProxyJump=jumpuser@bastion.example'` to the
new host's `host_vars/<hostname>/0_all/` in a separate YAML file. The wizard
records the endpoint; it does not create a route, port forward or bastion.
It also cannot distinguish overlapping private addresses behind different
bastions; use distinct SSH aliases for those endpoints.

Use `playbooks/bootstrap/users.yaml` and `playbooks/bootstrap/keys.yaml`
first if the configured public key does not work. Limit both to the new
host. Prompt with `--ask-pass --ask-become-pass` as needed; do not save the
password in inventory. If password-based become times out on Ubuntu 26.04
with `sudo-rs`, check whether `/usr/bin/sudo.ws` is installed. If so, use
`-e ansible_become_exe=/usr/bin/sudo.ws` for that initial connection rather
than changing the system-wide sudo alternative.

Before running `playbooks/profile/bootstrap_minimal.yaml`, verify a **fresh**
public-key login and `sudo -n id -u` returning `0` (rsync runs noninteractively).
Keep console access: bootstrap restarts SSH, disables password login, and
can reboot. Check the hardening role's `ssh_server_ports` and `ssh_listen_to`
against the guest's actual listener, not against `ansible_port`. For an
IPv6-only SSH path, explicitly retain an IPv6 listener (e.g.
`ssh_listen_to: ['::']`, `network_ipv6_enable: true`) and verify package
mirrors and registries are reachable from the guest. Use a DHCP reservation
or stable DNS for a LAN address that must survive a reboot.

### Deployment and ingress

After bootstrap, run `playbooks/profile/node_private.yaml`, again with
`--limit <hostname>`. Caddy serves plain HTTP without a hostname requirement.
By default Docker publishes port 80 on all interfaces. The standalone UFW
and UFW Docker plays target `web:!web_private`, not private hosts. Restrict the
published port to the intended network or proxy using a Docker-aware
firewall or provider network policy; do not assume UFW alone filters it.
For a proxied VPS, provision the proxy's route to the origin and public DNS
and TLS separately. The SSH port forward does not forward HTTP.

`playbooks/profile/all_minimal.yaml` (bootstrap, then the deploy plays of
servers and nodes) can bootstrap and deploy Caddy on the same host; public
DNS, server, VPN and UFW Docker steps skip it. It does not run all
of the optional tasks in `node_private.yaml`, and opting into `analytics_node`
also selects the shared certificate-copy play in `all_minimal.yaml`. Prefer
`node_private.yaml` for a private origin with optional services.

Unattended examples (use staging; the playbook writes the selected inventory):

    ansible-playbook -i inventory/staging.yml playbooks/ansible/node/add_host_private.yaml \
      -e prompting_engine_interactive=false \
      -e '{"setup_node_prompt_answers": {"private_hostname": "kw-ubuntu-1", "country_code": "ru",
           "ssh_address": "192.168.1.210", "default_relation_host_choice": "hostvds-hk-1"}}'

    ansible-playbook -i inventory/staging.yml playbooks/ansible/node/add_host_private.yaml \
      -e prompting_engine_interactive=false \
      -e '{"setup_node_prompt_answers": {"private_hostname": "nat-vps-1", "country_code": "de",
           "ssh_address": "ssh.provider.example", "ssh_port": 22051, "private_domain": "internal.example",
           "default_relation_host_choice": "hostvds-hk-1"}}'

A domain outside Cloudflare
--------------------------

DNS automation (`playbooks/dns/*`, the `domain_management` role) and the
DNS-01 challenge of the Remnawave node speak to Cloudflare only. A domain
hosted elsewhere still works, with two "no" answers:

- `dns_managed: false` leaves the host out of `domain_management`. Nothing
  creates, checks or deletes its records: add an A record to its address for
  every name in its `domains`
  (`ansible -i inventory/production.yml <hostname> -m debug -a var=domains`;
  a node also has the shared `net-global-…`/`chain-global-…` names) at your
  DNS provider before deploying it. Records without the `managed-by=ansible`
  tag are never touched by the sync, so a hand-made record on a round-robin
  `net-…`/`chain-…` name of a Cloudflare zone survives next to the managed
  ones.
- `remna_use_dns01_cloudflare: false` writes
  `remna_node_use_dns01_cloudflare: false` to `vpn_node/remna.yaml`
  (`group_vars/vpn_node` sets `true`). Caddy then gets the node's
  certificates through HTTP-01 / TLS-ALPN-01: ports 80 and 443 of its names
  must reach the host, and the cover passes both challenges on to Caddy.

One domain can serve every purpose: register it as both `main` and `xray` in
the panel's catalog (`vpn_server_remnawave_node_base_domains`). The node's own
name, its exit (`net-<geo>-<protocol>`) and entry (`chain-<geo>-<protocol>`)
names then all sit on it, with distinct prefixes.

Unattended, for such a node:

    -e '{"setup_node_prompt_answers": {..., "dns_managed": false, "remna_use_dns01_cloudflare": false}}'

Domains of a `vpn_node` host
-----------------------------

Its `1_domains.yaml` holds `domains_node` (the location indexes and optional
base-domain subsets) and `host_relations`. The panel catalog accepts ordered
lists and legacy strings. `inventory/group_vars/vpn_node/domain_generator.yaml`
builds `domains_keys` from them: the primary string `main`, `main_extra` aliases,
and every `remna_node` entry of
`domains_node_remna_node_spec`, on the base domains of the panel its
`host_relations` resolve to (`vpn_server_remnawave_node_base_domains` of that
panel's `host_vars`). `domains_node.remna_node_types` narrows the entries,
`domains_node.remna_node_extra` adds some. `domains` is flattened from
`domains_keys` in `group_vars/all/0_defaults/domains.yaml`.

The unattended answers are `node_main_base_domains` and
`node_xray_base_domains` (default: the panel's first entry); plain hosts can use
`extra_base_domains` for aliases. The relation is asked before these selections.

In `host_vars/<panel>/0_all/1_domains.yaml`, declare the panel's supported domains:

```yaml
vpn_server_remnawave_node_base_domains:
  main: [hosts.example.com, hosts.example.net]
  xray: [vpn.example.com, vpn.example.net]
```

Both keys accept a non-empty list or a legacy string of bare lowercase DNS
names. Lists preserve order and remove duplicates. Select a subset per node:

```yaml
domains_node:
  base_domains:
    main: [hosts.example.net]
    xray: [vpn.example.com, vpn.example.net]
  net_location_index: 4
  chain_location_index: 4
```

An omitted selection key takes only the first entry of that key, so a node
declares nothing unless it wants another domain, or more than one. The generated
`1_domains.yaml` writes only a selection that differs from this. An explicit
selection must be non-empty and registered on the related panel. `main` and
`xray` selections are independent; their list positions are not paired.
The first selected `main` domain is the primary service/control hostname;
remaining own hostnames go into `domains_keys.main_extra`. DNS, Caddy and
certificate consumers include those aliases. `host_relations` still selects
the panel and its credentials, even if several panels share domain bases.

Existing strings need no migration. Adding a catalog entry at the end changes
no node until one declares it; changing the first entry moves every node that
declares nothing, so pin those first. Adding domains to nodes can renumber
generated remarks, outbounds and route
IDs; preview panel playbooks with `--check --diff` and review route-ID limits.
Deploy DNS, Caddy/node configuration and certificates before generating the
panel's config profiles, snippets, nodes and hosts; then run
`remnawave_verify.yaml`. Ensure all chosen DNS zones have provider credentials.

Run it
------

    ansible-playbook -i inventory/production.yml playbooks/ansible/node/add_host_initial.yaml

The play must run against the inventory, with localhost listed in it, so
that `group_vars/all` (the region matchers) applies to the controller, and
with a write token in `netbox_token` when the inventory is NetBox. For a
static inventory pass `-i inventory/production.ini`.

Unattended, e.g. for a host in Germany:

    ansible-playbook -i inventory/production.yml playbooks/ansible/node/add_host_initial.yaml \
      -e prompting_engine_interactive=false \
      -e '{"setup_node_prompt_answers": {"provider": "hetzner", "country_code": "de", "index": 14,
           "ip_address": "203.0.113.10", "groups": ["vpn_node", "analytics_node", "backup_restic_node"],
           "net_location_index": 15, "chain_location_index": 15,
           "default_relation_host_choice": "play2go-nl-3"}}'

Role variables
--------------

| Variable | Default | Description |
| --- | --- | --- |
| `setup_node_private` | `false` | Private HTTP origin: free hostname, explicit `country_code`, internal suffix, no public DNS or billing setup. |
| `setup_node_private_domain_default` | `local` | Internal domain suffix offered at the prompt. |
| `setup_node_templates_skip` | `3_infrastructure.yaml.j2` (private) or `0_country.yaml.j2` | Files of this role's `templates/host/0_all/` not written. |
| `setup_node_inventory_dir` | directory of the inventory the play runs with, else `inventory/` of the project | Where `host_vars/` lives. |
| `setup_node_groups_required` | `general_vps_prepare`, `domain_management` | Groups every host joins. |
| `setup_node_groups_optional` | `vpn_node`, `analytics_node`, `backup_restic_node` | Groups offered at the prompt (value: label). |
| `setup_node_groups_optional_default` | all three | The ones chosen when Enter is pressed. |
| `setup_node_templates_always` | `0_all` | Template directories rendered for every host. |
| `setup_node_remna_protocol_types` | `vless_reality_tcp`, `vless_reality_xhttp` | Protocols offered at the prompt. |
| `setup_node_relation_host_groups` | `analytics_server`, `vpn_server_remnawave` | Groups whose hosts are offered as the default relation host. |
| `setup_node_backup_restic_remotes` | keys of `backup_restic_node_remotes_base` | Remotes written to `backup_restic_node/backup_restic_node.yaml`, each with a generated restic key. |
| `setup_node_prompt_answers` | `{}` | Preset answers by prompt id, for unattended runs. |

The prompts are in `vars/prompts/host.yml`; every answer is set as the
fact `initial_configure_host_<id>`, and the role adds
`initial_configure_host_hostname`, `initial_configure_host_base_domain_name`
and `initial_configure_host_default_relation_host` for the templates.

Templates
---------

- `host/0_all/0_country.yaml.j2`: `country_code`, for a private host only.
- `host/0_all/1_domains.yaml.j2`: for a `vpn_node` host, `domains_node`
  with location indexes, and `base_domains` when the selection is not the
  panel's first entry; for any other,
  `domains_keys.main`, optional `main_extra` aliases, and an empty
  `remna_node`. Then `host_relations.default`.
- `host/0_all/2_domains.yaml` of `setup/common`: how to add or override DNS
  records and define `host_relations` (resolved by
  `kwtoolset/resolve_host_relations`), as comments.
- `host/vpn_node/remna.yaml.j2`: `remna_node_primary_protocol_type`.
- `host/vpn_node/caddy.yaml`: `caddy_occupy_HTTPS`, commented out.
- `host/backup_restic_node/backup_restic_node.yaml.j2`: the postgres
  location and one restic key per remote.

Requirements
------------

- ansible-core 2.19 or newer, for the prompting engine.
- The `ansible-prompting-engine` role and the `community.general`
  collection, both in `roles/requirements.yaml`.
