configure_remnawave_panel_reset
===============================

Wipes the data of a Remnawave panel. It is meant for a development panel
whose database is thrown away again and again. Launcher:
`playbooks/maintenance/remnawave_panel_reset.yaml`.

    ansible-playbook -i inventory/staging.yml playbooks/maintenance/remnawave_panel_reset.yaml \
      -l hostvds-hk-1 -e remnawave_panel_reset_confirm=hostvds-hk-1

1. Refuses to run unless `remnawave_panel_reset_confirm` is the panel's
   inventory hostname.
2. Backs up and downloads the database with `configure_remnawave_panel_get_backup`:
   a fresh dump through the backup runner of `install_backup_node_postgres`,
   fetched to `temp/` of the repository under a unique name. The next timer run
   overwrites the dump on the host with the empty database, so the downloaded
   copy is the one to keep. Pass `-e remnawave_panel_reset_backup=false` only
   when the database is too broken to dump.
3. Takes the panel compose project down and removes its database volume
   (`remnawave-db-data`). Redis keeps nothing on disk.
4. Starts the project again and waits for the healthchecks. Postgres
   initialises an empty database with the host_vars password, and the panel
   creates its schema.
5. Runs `configure_remnawave_panel_credentials` with `crpc_renew_kinds:
   [panel_token, node_secret]`. The superadmin is registered again with the
   same host_vars credentials. The panel API tokens and the node `SECRET_KEY`
   are issued again and replace the old, now void, ones in host_vars.

The caddy-security portal (`users.json`: its admin, API keys and
authenticator) is not touched: it guards the panel and holds no panel data.

Dropping the volume is used instead of deleting the data through the panel
API. It needs no knowledge of the API's resources, and it cannot leave
anything behind (keygen keys, settings, internal squads).

Afterwards, configure the panel with
`playbooks/anti_censorship/server/remnawave_generate_all.yaml`. Then
redeploy what uses the new tokens and `SECRET_KEY`: subscription page, mini
app, bots, and the nodes relating to this panel.

Check mode shows the plan. It stops nothing, removes nothing and issues
nothing.

| Variable | Default | Description |
| --- | --- | --- |
| `remnawave_panel_reset_confirm` | `""` | Must be the inventory hostname. |
| `remnawave_panel_reset_backup` | `true` | Dump and download the database first. |
| `remnawave_panel_reset_volumes` | `[remnawave-db-data]` | Volumes removed. |
| `remnawave_panel_reset_up_timeout` | `300` | Seconds to wait for the healthchecks. |
| `remnawave_panel_reset_renew_kinds` | `[panel_token, node_secret]` | Credential kinds issued again. |
