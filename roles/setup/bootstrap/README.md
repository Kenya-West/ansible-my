setup/bootstrap
===============

Step 1 of the initial configuration of this project, on the controller. It
was `playbooks/ansible/bootstrap/*.yaml` before; the playbook
`playbooks/scenarios/initial_configure_step1.yaml` is now only its launcher.

What it does
------------

1. Makes sure the NetBox inventory file exists. When it is missing, the
   NetBox URL is asked for and `templates/inventory/netbox.yml.j2` of
   `setup/common` is written in its place; its file name (`production`) is
   the environment, the `env:production` tag it reads.
2. Adds `localhost` to NetBox (cluster `Local`, `ansible_connection: local`,
   `ansible_become: false` in its `local_context_data.ansible`) with a
   `group:` tag per group of `setup_bootstrap_localhost_sections`, so that
   the controller can be a target of the playbooks. Missing roles, cluster
   types, clusters, sites and tags are created.
3. Asks for the standard username (through the `ansible-prompting-engine`
   role) and makes it the name of the first user of `users_to_set` in
   `group_vars/general_vps_prepare/users.yaml`.
4. Renders `templates/group_vars_initial/` into
   `group_vars/all/z_common_hosts_secrets/`: the user file with a generated
   root password, and the `become` settings of every host.

Run it
------

    ansible-playbook -i inventory/production.yml playbooks/scenarios/initial_configure_step1.yaml

You need a NetBox API token with write access; it is asked for (hidden)
when `netbox_token` is not set yet, and written to
`group_vars/all/z_common_hosts_secrets/0_all/1_inventory.yaml`. Without an
inventory yet, run it the same way: the file is created first. The questions are asked once, on the
controller.

Unattended:

    ansible-playbook -i inventory/production.yml playbooks/scenarios/initial_configure_step1.yaml \
      -e prompting_engine_interactive=false \
      -e '{"setup_bootstrap_prompt_answers": {"standard_user": "alice", "netbox_url": "https://netbox.example.com", "netbox_token": "nbt_..."}}'

Role variables
--------------

| Variable | Default | Description |
| --- | --- | --- |
| `setup_bootstrap_inventory_dir` | directory of the inventory the play runs with, else `inventory/` of the project | Where `group_vars/` and the inventory file live. |
| `setup_bootstrap_inventory_file` | the YAML inventory the play runs with, else `production.yml` in the directory above | The NetBox inventory file; created when missing. |
| `setup_bootstrap_inventory_env` | its file name without extension | The environment (`env:<name>` tag) of the inventory and of localhost. |
| `setup_bootstrap_netbox_url` | the `api_endpoint` of the inventory file, else asked for | NetBox URL. |
| `setup_bootstrap_netbox_token_file` | `group_vars/all/z_common_hosts_secrets/0_all/1_inventory.yaml` | Where the asked-for token is written as `netbox_token` (never overwritten). |
| `setup_bootstrap_localhost_name` | `localhost` | Name of the controller in NetBox. |
| `setup_bootstrap_localhost_sections` | `general_vps_prepare`, `vpn_node`, `analytics_node`, `analytics_server`, `proxy_client`, `backup_restic_server`, `backup_restic_node` | Groups localhost joins. |
| `setup_bootstrap_localhost_context` | `ansible_connection: local`, `ansible_become: false` | Host variables of localhost, in its `local_context_data.ansible`. |
| `setup_bootstrap_users_file` | `group_vars/general_vps_prepare/users.yaml` | The file whose first user is renamed. |
| `setup_bootstrap_render` | `group_vars_initial/all/z_common_hosts_secrets` | Template trees rendered into the inventory directory. |
| `setup_bootstrap_prompt_answers` | `{}` | Preset answers by prompt id, for unattended runs. |

The prompts are in `vars/prompts/users.yml` and `vars/prompts/netbox.yml`.
The answers are set as the facts `standard_user`, `setup_bootstrap_netbox_url`
and `setup_bootstrap_netbox_token`.

Requirements
------------

- ansible-core 2.19 or newer, for the prompting engine.
- The `ansible-prompting-engine` role and the `community.general` and
  `netbox.netbox` collections, all in `roles/requirements.yaml`.
- `pynetbox` 7.6 or newer for the controller's Python (NetBox v2 `nbt_`
  tokens need it).
