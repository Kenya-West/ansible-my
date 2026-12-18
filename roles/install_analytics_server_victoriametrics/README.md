# install_analytics_server_victoriametrics

Deploys VictoriaMetrics (Docker Compose, behind Caddy, basic auth) to
`analytics_server` hosts, into `/home/<standard_user>/analytics-server/victoriametrics`.
Prometheus remote-writes into it, so it is the long-term metrics store
(`--retentionPeriod=1`, one month). Data lives in `data/`.

## Backups

`tasks/backup.yml` (tag `backup`; it also runs on untagged and `update_config_hard`
runs) is installed when `analytics_server_backup_enabled`. That is set in
`inventory/group_vars/analytics_server/backup.yaml` and is true when the host is in
`backup_restic_node`. Otherwise the timer, scripts and `vmbackup.env` are removed,
and so are they with `role_state: absent`. Backup data is never deleted.

- User timer `analytics-victoriametrics-backup` (`*-*-* 02:30:00` + up to 10 min)
  runs `backup.sh`. On `analytics_node` hosts it is wrapped in `monitor-cronjob.sh`
  (job `victoriametrics_backup`).
- `backup.sh` runs `victoriametrics/vmbackup` on the `caddy` network. vmbackup asks
  the server for a snapshot, copies it incrementally into
  `/etc/analytics_server/backup/victoriametrics` and deletes the snapshot.
  The snapshot URL and its credentials come from `vmbackup.env` (`0600`, read with
  `-envflag.enable`), never from the command line.
- The vmbackup/vmrestore tag is the version the running server reports
  (`/victoria-metrics-prod -version`), unless `victoriametrics_backup_vmutils_tag`
  is set.
- Autorestic ships `/etc/analytics_server/backup` (location `analytics_server`, daily
  at 04:00). The live `data/` is excluded from `home_user`. Restic's monthly/yearly
  snapshots keep metrics older than the server's one-month retention.

```bash
systemctl --user start analytics-victoriametrics-backup   # run now
journalctl --user -u analytics-victoriametrics-backup
```

### Restore

```bash
cd ~/analytics-server/victoriametrics
./restore.sh                     # latest local backup, asks first
./restore.sh -y /path/to/backup  # a victoriametrics/ dir restored from restic
```

It stops VictoriaMetrics, runs `vmrestore` (data that is not in the backup is
removed from `data/`) and starts it again. For an older backup, restore the
`analytics_server` location with the autorestic project's `restore-specific.sh`
first.

| Variable | Default |
| --- | --- |
| `victoriametrics_backup_dir` | `<analytics_server_backup_location_root_path>/victoriametrics` |
| `victoriametrics_backup_calendar` | `analytics_server_backup_calendar` |
| `victoriametrics_backup_vmutils_tag` | `""` (match the server) |
| `victoriametrics_backup_network` | `caddy` |
| `victoriametrics_backup_timeout` | `2h` |
