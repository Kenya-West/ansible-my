setup/bootstrap
===============

Step 1 of the initial configuration of this project, on the controller. The
playbook `playbooks/ansible/initial_configure_step1.yaml` is its launcher.

What it does
------------

1. Asks for the standard username (through the `ansible-prompting-engine`
   role) and makes it the name of the first user of `users_to_set` in
   `group_vars/general_vps_prepare/users.yaml`.
2. Renders `templates/group_vars_initial/` into
   `group_vars/all/z_common_hosts_secrets/`: the user file with a generated
   root password (one that exists is kept), and the `become` settings of every
   host.
3. Makes sure the inventory exists. When the file given with `-i` is missing,
   it asks where the hosts live:
   - **static**: `inventory/<env>.ini` is written from
     `templates/inventory/static.ini.j2` of `setup/common`;
   - **netbox**: the role [`setup/netbox`](../netbox/README.md) asks for the
     URL and the token, initializes NetBox and writes `inventory/<env>.yml`.

   The extension of the file is the default answer, and follows the answer.
4. Puts `localhost` in that inventory, without letting plays change it by
   accident: tagged `opt-in` in NetBox, in `[opt_in_skipped]` of an INI file.

Run it
------

    ansible-playbook -i inventory/production.yml playbooks/ansible/initial_configure_step1.yaml   # NetBox
    ansible-playbook -i inventory/production.ini playbooks/ansible/initial_configure_step1.yaml   # static file

It can be run again: what exists is kept.

Unattended:

    ansible-playbook -i inventory/production.ini playbooks/ansible/initial_configure_step1.yaml \
      -e prompting_engine_interactive=false \
      -e '{"setup_bootstrap_prompt_answers": {"standard_user": "alice", "inventory_kind": "static"}}'

    ansible-playbook -i inventory/production.yml playbooks/ansible/initial_configure_step1.yaml \
      -e prompting_engine_interactive=false \
      -e '{"setup_bootstrap_prompt_answers": {"standard_user": "alice", "inventory_kind": "netbox",
           "netbox_url": "https://netbox.example.com", "netbox_token": "nbt_..."}}'

Role variables
--------------

| Variable | Default | Description |
| --- | --- | --- |
| `setup_bootstrap_inventory_dir` | directory of the inventory given with `-i`, else `inventory/` of the project | Where `group_vars/` and the inventory file live. |
| `setup_bootstrap_inventory_kind` | asked for | What a missing inventory file becomes: `netbox` or `static`. |
| `setup_bootstrap_static_localhost_groups` | `domain_controller`, `opt_in_skipped` | Sections localhost is added to when an existing INI file does not list it. |
| `setup_bootstrap_static_localhost_context` | `ansible_connection: local`, `ansible_become: false` | Its variables there. |
| `setup_bootstrap_users_file` | `group_vars/general_vps_prepare/users.yaml` | The file whose first user is renamed. |
| `setup_bootstrap_secrets_file` | `group_vars/all/z_common_hosts_secrets/1_general_vps_prepare/user.yaml` | Where an existing `root_password` is read from. |
| `setup_bootstrap_render` | `group_vars_initial/all/z_common_hosts_secrets` | Template trees rendered into the inventory directory. |
| `setup_bootstrap_prompt_answers` | `{}` | Preset answers by prompt id, for unattended runs: `standard_user`, `inventory_kind`, `netbox_url`, `netbox_token`. |

Requirements
------------

- ansible-core 2.19 or newer, for the prompting engine.
- The `ansible-prompting-engine` role and the `community.general` collection,
  both in `roles/requirements.yaml`; for NetBox, what `setup/netbox` needs.
