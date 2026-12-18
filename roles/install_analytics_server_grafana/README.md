# install_analytics_server_grafana

Deploys Grafana (Docker Compose, behind Caddy) to `analytics_server` hosts, into
`/home/<standard_user>/analytics-server/grafana`. All of Grafana's state (users,
dashboards, alert rules, datasources) is the SQLite file `grafana_data/grafana.db`.

## Backups

`tasks/backup.yml` (tag `backup`; it also runs on untagged and `update_config_hard`
runs) is installed when `analytics_server_backup_enabled`. That is set in
`inventory/group_vars/analytics_server/backup.yaml` and is true when the host is in
`backup_restic_node`. Otherwise the timer and scripts are removed, and so are they
with `role_state: absent`. Backup data is never deleted.

- User timer `analytics-grafana-backup` (`*-*-* 02:30:00` + up to 10 min) runs
  `backup.sh`. On `analytics_node` hosts it is wrapped in `monitor-cronjob.sh`
  (job `grafana_backup`), like the other timers.
- `backup.sh` copies the live database with SQLite's online-backup API, inside a
  throwaway `python:3-alpine` container. It runs `PRAGMA integrity_check` on the copy
  and replaces `/etc/analytics_server/backup/grafana/grafana.db` only when the check
  passes.
- Autorestic ships `/etc/analytics_server/backup` (location `analytics_server`, daily
  at 04:00). The live `grafana.db*` is excluded from `home_user`.

```bash
systemctl --user start analytics-grafana-backup   # run now
journalctl --user -u analytics-grafana-backup
```

### Restore

```bash
cd ~/analytics-server/grafana
./restore.sh                      # latest local snapshot, asks first
./restore.sh -y /path/grafana.db  # a snapshot restored from restic
```

It stops Grafana, keeps the current database as
`grafana.db.before-restore-<time>`, puts the snapshot in place (owner 472) and starts
Grafana. For an older snapshot, restore the `analytics_server` location with the
autorestic project's `restore-specific.sh` first.

| Variable | Default |
| --- | --- |
| `grafana_backup_dir` | `<analytics_server_backup_location_root_path>/grafana` |
| `grafana_backup_calendar` | `analytics_server_backup_calendar` |
| `grafana_backup_helper_image` | `python:3-alpine` |
| `grafana_backup_timeout` | `30min` |
