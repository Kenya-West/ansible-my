setup/netbox
============

Initializes NetBox as the inventory of this project, on the controller. An
empty instance is enough. The playbook `playbooks/ansible/netbox/initialize.yaml`
is its launcher; step 1 of the initial configuration (`setup/bootstrap`) runs
the role too when NetBox is chosen there.

NetBox is one of two kinds of inventory. A static INI file needs none of this:
choose it in step 1.

What it does
------------

1. Settles the NetBox URL and the API token: from the inventory file and
   `netbox_token`, else asked for. NetBox has to accept both before anything is
   written.
2. Writes the token to
   `group_vars/all/z_common_hosts_secrets/0_all/1_inventory.yaml` and the
   missing inventory files (`inventory/<env>.yml`).
3. Creates what NetBox misses, and only that:
   - tags `env:<env>`, `group:<group>` for the groups the playbooks target,
     `type:vps`, `type:local` and `opt-in`;
   - a region per continent (countries are added under them with their first
     host);
   - roles `VPS` and `Workstation`, cluster types `VPS provider` and `Local`,
     cluster `Local`, site `Home`;
   - `localhost`, in `general_vps_prepare` and `domain_controller`, tagged
     `opt-in`: plays skip it unless `--limit localhost`.
4. Imports the hosts of static INI inventories, if asked to.

Records that exist are not changed. An imported host that is in NetBox already
gets the tags, connection variables and primary address it misses. So the role
can be run again at any time, also after an interrupted run.

Run it
------

    ansible-playbook -i inventory/production.yml playbooks/ansible/netbox/initialize.yaml

`--check` shows the plan and writes nothing. Unattended:

    ansible-playbook -i inventory/production.yml playbooks/ansible/netbox/initialize.yaml \
      -e prompting_engine_interactive=false \
      -e '{"setup_netbox_prompt_answers": {"netbox_url": "https://netbox.example.com",
           "netbox_token": "nbt_...", "import_files": ["production.ini", "staging.ini"]}}'

The log (`logs/ansible-log.log`) does not get the answers, but your shell
history does; `-e @file.json` avoids that.

Import of INI files
-------------------

The environment of a file is its name. Files imported together are compared: a
group a host has in some of its environments only becomes `group:<group>@<env>`.

| In the INI file | In NetBox |
| --- | --- |
| host `<provider>-<country>-<n>` | VPS in the cluster and site of its provider |
| any other host | machine in cluster `Local`, site `Home` |
| sections, child sections included | `group:` tags; `web` is left out where the inventory computes it |
| `[opt_in_skipped]` | tag `opt-in` |
| `ansible_host` | primary IPv4, or a connection variable for a DNS name |
| `ansible_port`, `ansible_connection`, `ansible_become`, `ansible_become_exe` | `local_context_data.ansible` |
| any other variable (`ansible_become_pass`, ...) | not imported; named in the report, without its value |

A `localhost` of an INI file is imported with the groups it has there. Without
`[opt_in_skipped]` it gets no `opt-in` tag, and plays without `--limit` change
the controller, as they did with the INI file.

An address used by two hosts stops the run before anything is written. The INI
files are only read. Archive them outside `inventory/` afterwards.

Role variables
--------------

| Variable | Default | Description |
| --- | --- | --- |
| `setup_netbox_inventory_files` | the `*.yml` the play runs with, else the `*.yml` next to a static file, else `inventory/production.yml` | The inventory files; missing ones are written. |
| `setup_netbox_instance_url` | `api_endpoint` of an inventory file, else asked for | NetBox URL. |
| `setup_netbox_import_files` | `[]` | Paths of INI files to import. |
| `setup_netbox_import_ask` | `true` | Offer the `*.ini` next to the inventory file for import. |
| `setup_netbox_localhost` | `true` | Add the controller. |
| `setup_netbox_localhost_groups` | `general_vps_prepare`, `domain_controller` | Its groups. |
| `setup_netbox_localhost_context` | `ansible_connection: local`, `ansible_become: false` | Its connection variables. |
| `setup_netbox_prompt_answers` | `{}` | Preset answers by prompt id: `netbox_url`, `netbox_token`, `import_files`. |

Names, colors, groups and other shapes are the `setup_netbox_*` defaults of
[`setup/common`](../common/defaults/main.yml).

Requirements
------------

- NetBox 4.5 or newer, and a v2 API token (`nbt_...`) with write access.
- The `ansible-prompting-engine` role and the `netbox.netbox` collection (it
  reads the inventory), both in `roles/requirements.yaml`.
