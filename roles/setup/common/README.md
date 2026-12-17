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

netbox_context
--------------

Settles where NetBox is and which environments a new host joins, from the
NetBox inventories (`netbox_vars` or `netbox.netbox.nb_inventory` configs) the play runs
with: `setup_netbox_api` (`url`, `token`, `validate_certs`) and
`setup_netbox_envs_final`. The environment of an inventory is its file name
(`inventory/staging.yml` → `env:staging`). Fails when NetBox cannot be
named or `netbox_token` is unset.

netbox_add_host
---------------

Adds a host to NetBox, or new groups to a host already in it, following the
shape of the existing records. Used by `setup/node`, `setup/server` and
`setup/bootstrap`. It needs `pynetbox` 7.6 or newer on the controller.

- VPS: cluster `<provider>` (found by name, case ignored, else created with
  type `vps-provider`), site `<cluster> <CC>` (slug `<provider>-<cc>`, region
  from another site of the same country), role `VPS`.
- Local machine: cluster `Local`, site `Home`, role `Workstation`.
- With an address: interface `eth0`, `<address>/32` on it, primary IPv4.
- Tags: `env:<env>`, `group:<group>`, and for a VPS `provider:`, `country:`,
  `region:`, `type:vps` (`type:local` otherwise). Missing tags, roles,
  cluster types, clusters and sites are created; existing ones are left as
  they are. A host already in NetBox keeps its tags. When it is also in
  environments other than the target ones, its new groups are written as
  `group:<group>@<env>`, so that they apply in the target environments only.
- Ends with `meta: refresh_inventory`.

| Variable | Default | Description |
| --- | --- | --- |
| `setup_netbox_add_host_name` | | The inventory hostname. |
| `setup_netbox_add_host_groups` | | The groups it joins. |
| `setup_netbox_add_host_address` | none | Its IPv4 address. |
| `setup_netbox_add_host_type` | `vps` | `vps` or `local`. |
| `setup_netbox_add_host_provider` | | VPS: the provider, as in the hostname. |
| `setup_netbox_add_host_country_code` | | VPS: the two-letter country code. |
| `setup_netbox_add_host_context` | `{}` | Host variables kept in `local_context_data.ansible` (`ansible_host`, `ansible_port`, `ansible_connection`, `ansible_become`, `ansible_become_exe`), read by the inventory. |
| `setup_netbox_url` | `api_endpoint` of the NetBox inventory in use | NetBox URL. |
| `setup_netbox_token` | `netbox_token` | API token with write access. |
| `setup_netbox_envs` | environments of the NetBox inventories in use | Environments of a new host. |

The other `setup_netbox_*` defaults name the roles, cluster types, the local
cluster and site, the interface, and the tag colors.

templates/inventory/netbox.yml.j2
---------------------------------

The NetBox inventory of one environment (`setup_netbox_inventory_env`,
`setup_netbox_url`), written by `setup/bootstrap` as
`inventory/<env>.yml`. It uses the project's `netbox_vars` inventory plugin
(`inventory_plugins/`, registered in `ansible.cfg`), so `token` can be
`{{ netbox_token }}` from `group_vars/all`. See "Inventory in NetBox" in the project README.

templates/host/0_all
--------------------

The `host_vars/<hostname>/0_all/` files every host gets, whether `setup/node`
or `setup/server` adds it: `2_domains.yaml`, the documentation of the
additional DNS records and of `host_relations`, as comments.
