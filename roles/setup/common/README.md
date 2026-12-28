setup/common
============

Task files shared by the roles under `roles/setup/`. The role does nothing
when included as a whole; include one of its task files with `tasks_from`.

render_tree
-----------

Writes a tree of templates and plain files, kept in a role, into a directory
of this project on the controller. Files ending with `.j2` are rendered and
lose the extension; every other file is copied byte for byte, so Jinja meant
for the inventory (`"{{ inventory_hostname }}"` in a plain `.yaml`) survives.
Nothing needs rsync or `become`.

```yaml
- ansible.builtin.include_role:
    name: setup/common
    tasks_from: render_tree
  vars:
    setup_render_tree_src: "{{ role_path }}/templates/host/0_all"
    setup_render_tree_dest: "{{ inventory_dir }}/host_vars/ovh-sg-2/0_all"
```

| Variable | Default | Description |
| --- | --- | --- |
| `setup_render_tree_src` | | Source directory, absolute path. |
| `setup_render_tree_dest` | | Destination directory; created when missing. |
| `setup_render_tree_file_mode` | `0664` | Mode of the written files. |
| `setup_render_tree_dir_mode` | `0775` | Mode of the created directories. |
| `setup_render_tree_skip` | `[]` | Paths relative to the source, as kept in it (`.j2` included), not written. |
| `setup_render_tree_force` | `true` | `false` keeps the files already in the destination and writes only the missing ones. |

generate_passwords
------------------

Generates random passwords as facts, `initial_configure_generated_password_<name>`
by default, for the templates of `setup/secrets` and `setup/server`. Nothing is
logged.

```yaml
- ansible.builtin.include_role:
    name: setup/common
    tasks_from: generate_passwords
  vars:
    setup_generate_passwords:
      - name: analytics_server_victorialogs
      - name: vpn_common_frp_token
        length: 15
```

| Variable | Default | Description |
| --- | --- | --- |
| `setup_generate_passwords` | | The passwords: `name`, optional `length`. |
| `setup_generate_passwords_length` | `50` | Length of a password without its own. |
| `setup_generate_passwords_special_chars` | `-=+!#$()[]` | Special characters allowed. |
| `setup_generate_passwords_prefix` | `initial_configure_generated_password_` | Prefix of the facts. |

inventory_add_host
------------------

Adds `setup_inventory_host` to every inventory the play runs with, NetBox or
static, and reads the inventory again. Used by `setup/node` and
`setup/server`. Several `-i` of different kinds all get the host.

```yaml
- ansible.builtin.include_role:
    name: setup/common
    tasks_from: inventory_add_host
  vars:
    setup_inventory_host:
      name: hetzner-de-1
      groups: [general_vps_prepare, vpn_node]
      address: 203.0.113.10          # or a DNS name
      type: vps                      # or local
      provider: hetzner              # vps only
      country_code: de               # vps only
      context: {ansible_port: "22"}  # optional connection variables
```

It sets `setup_inventory_written` for reports, and uses:

- `inventory_context`: `setup_inventory_sources`, the inventories in use with
  their kind (`netbox`, `static`, `other`) and environment, the file name;
- `static_add_host`: a line in each section of the INI file, which is backed up
  first; `vpn_node` and `web_private` are kept children of `web`;
- `netbox_add_hosts`: see below.

netbox_add_hosts
----------------

Creates what NetBox misses: the hosts of `setup_netbox_hosts` and, with
`setup_netbox_structure: true`, the objects every environment uses (see
[`setup/netbox`](../netbox/README.md)). It reads NetBox once, plans with the
filters of `filter_plugins/netbox_inventory.py`, shows the plan, and sends one
bulk request per kind of object. In check mode it stops after the plan.

- VPS: cluster `<provider>` (found by name, case ignored), site
  `<cluster> <CC>` in the region of its country, role `VPS`.
- Local machine: cluster `Local`, site `Home`, role `Workstation`.
- With an address: interface `eth0`, `<address>/32` on it, primary IPv4.
- Tags: `env:<env>`, `group:<group>`, and for a VPS `provider:`, `country:`,
  `region:`, `type:vps` (`type:local` otherwise).
- Existing records are left as they are, except that a virtual machine gets the
  tags, connection variables and primary address it misses. When it is also in
  environments other than the target ones, its new groups are written as
  `group:<group>@<env>`, so that they apply in the target environments only.
- An address that belongs to another machine stops the run before any write.

| Variable | Default | Description |
| --- | --- | --- |
| `setup_netbox_url` | `api_endpoint` of the NetBox inventory in use | NetBox URL. |
| `setup_netbox_token` | `netbox_token` | API token with write access. |
| `setup_netbox_envs` | environments of the NetBox inventories in use | Environments of a new host. |
| `setup_netbox_groups` | the groups the playbooks target | The `group:` tags of the structure. |
| `setup_netbox_retries` | `4` | Retries of a request that got no answer. |

The other `setup_netbox_*` defaults name the roles, cluster types, the local
cluster and site, the interface, and the tag colors and descriptions. Country
names are in `vars/countries.yml`.

The filters have unit tests:

    python3 -m unittest discover -s roles/setup/common/tests

templates/inventory
-------------------

- `netbox.yml.j2`: the NetBox inventory of one environment, written by
  `setup/netbox` as `inventory/<env>.yml`. It uses the project's `netbox_vars`
  inventory plugin (`inventory_plugins/`, registered in `ansible.cfg`), so
  `token` can be `{{ netbox_token }}` from `group_vars/all`.
- `static.ini.j2`: the starter INI file, written by `setup/bootstrap` as
  `inventory/<env>.ini`.

templates/host/0_all
--------------------

The `host_vars/<hostname>/0_all/` files every host gets, whether `setup/node`
or `setup/server` adds it: `2_domains.yaml`, the documentation of the
additional DNS records and of `host_relations`, as comments.
