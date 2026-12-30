# Restic node backups

Backs up a node with [resticprofile](https://creativeprojects.github.io/resticprofile/)
and restic, scheduled by persistent **root-scoped systemd timers**. Root scope is
deliberate: full-filesystem backups need root access, without interactive sudo, new
sudoers rules, or sandbox options that prevent privilege elevation.

Requires systemd, the external `0x0I.systemd` role and a deployed rclone config
(`install_backup_node_rclone`). Installs the `resticprofile` package, which depends on
`restic`, if it is missing.

## Locations and remotes

```yaml
backup_restic_node_locations_base:       # all hosts
  home_user:
    from: "/home/{{ standard_user }}"    # one path
    to: [b2]                             # keys of backup_restic_node_remotes_base
    schedule: "*-*-* 00/2:00:00"         # systemd OnCalendar, host timezone

backup_restic_node_remotes_base:
  b2:
    type: rclone                         # restic backend: rclone, rest, s3, local, ...
    path: "b2:/bucket/{{ inventory_hostname }}/"
    # env: {}                            # optional environment, e.g. RESTIC_REST_USERNAME

backup_restic_node_remotes_additional:   # host_vars
  b2:
    key: <repository password>
```

`backup_restic_node_locations_additional` (host_vars) and any variable named
`backup_restic_node_locations_from_group_<group>` are merged into the locations, so a
group's tracked group_vars can add a location to every member host. Host locations win
on conflict. Example: `inventory/group_vars/analytics_server/backup.yaml` adds
`analytics_server` (Grafana and VictoriaMetrics snapshots), and
`excludes-analytics-server.txt` keeps the live copies of that state out of `home_user`.

A location whose `from` does not exist on the host is left out with a warning. Run the
playbook again once it exists.

## What is deployed

`~/backup-restic-node/resticprofile/`:

- `config/profiles.yaml`: profile `remote-<remote>` for each repository and
  `<location>-<remote>` for each location;
- `config/keys/<remote>.key`: repository passwords, mode 0600;
- `scripts/`: helpers; run them with sudo.

| Script | Does |
| --- | --- |
| `backup.sh <location>...`, `update.sh` | back up some or all locations |
| `forget.sh`, `prune.sh` | apply `restic_global_forget`, then free the space; accept `--dry-run` |
| `list.sh`, `ls-latest.sh`, `stats*.sh`, `info.sh`, `check.sh` | inspect repositories and configuration |
| `restore-specific.sh`, `restore.sh [dir]` | restore part of one location, or all of them |
| `init.sh` | open every repository, create the missing ones |
| `unlock.sh`, `unlock-force.sh` | remove stale, or all, restic locks |
| `key.sh`, `masterkey.sh` | print secrets |
| `forget-all.sh <location> --yes` | delete all snapshots of a location |

Retention and `latest` select snapshots by path rather than tag, so snapshots made by
autorestic (tags `ar:*`) are still listed, expired and restored.

The scripts loop over profiles instead of using a resticprofile group: a group with
`continue-on-error` returns success even if one of its profiles failed.

## Timers

| Unit | Default schedule |
| --- | --- |
| `resticprofile-backup-<location>` | `schedule` of the location, plus up to 5 minutes |
| `resticprofile-forget` | `restic_node_forget_calendar`: daily at 00:16 |
| `resticprofile-prune` | `restic_node_prune_calendar`: Sunday 03:30, plus up to 1 hour |

Runs on the same remote wait for each other for up to `restic_node_lock_wait` (`6h`).
Timers of locations that are no longer configured are removed. On `analytics_node` hosts
the jobs report `resticprofile_backup_<location>`, `resticprofile_forget` and
`resticprofile_prune` through the monitoring wrapper.

```bash
sudo systemctl list-timers 'resticprofile-*'
sudo journalctl -u resticprofile-backup-home_user.service
```

`tasks_from: systemd` reconciles only the timers, with `role_state` `present` or `absent`.
`playbooks/backup/node/remove_restic.yaml` removes the timers and the project.

## Migration from autorestic

With `restic_node_migrate_autorestic: true` (default) the role removes autorestic, but
only after it has opened the repositories and backed up every location. If any of that
fails, the play stops and autorestic keeps running. It removes:

- the `autorestic-*` units and older root cron jobs (`restic_node_legacy_cron_names`);
- the `autorestic_*` jobs in the Pushgateway, which would otherwise raise alerts;
- the binary, its eget records, and the `restic` that `autorestic install` put in
  `/usr/local/bin`;
- `~/backup-restic-node/autorestic`. It is kept if its config has a repository key that
  is not in the host's `backup_restic_node_remotes_additional`, and files the role did
  not create are kept too.

Locations need the new format first: replace `cron` with `schedule` and delete `options`.
The role stops on the old one.

### If something is broken

```bash
ansible-playbook -i inventory/production.yml playbooks/backup/node/restic.yaml \
  --limit=<host> --tags force_remove_autorestic
```

removes autorestic whatever the state of the host. No failure stops it:

- invalid locations, unknown remotes and missing directories are skipped;
- resticprofile is set up for the rest, and every location is backed up to the remotes
  that respond (at most `restic_node_force_backup_timeout`, `2h`, per location). Timers
  are installed for locations that failed too, so they retry;
- the autorestic timers, cron jobs, metrics, binary and files that exist are removed, and
  an autorestic that is running or hangs is ended.

The run ends with a list of the problems, and a warning if nothing could be backed up:
**the host then has no backups**. Two things are kept even then: an old project directory
whose config cannot be read or has a repository key that is not in the inventory, and
`/usr/local/bin/restic` if the packaged restic does not run.
