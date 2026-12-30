# configure_mise

Deploys global [mise](https://mise.jdx.dev) file tasks for `standard_user`
(`~/.config/mise/tasks`, available from any directory). mise itself comes
from `install_packages_extrepo` / `install_packages_ppa`; this role only warns
if it is missing.

## Remote scripts

Each entry of `configure_mise_remote_scripts` becomes two tasks in the
`configure_mise_remote_scripts_namespace` (default `vps`):

| Command | Effect |
| --- | --- |
| `mise run vps:dotenv-mask [args]` | run the cached script, download it first if missing or older than `ttl_days` (7) |
| `MISE_REMOTE_REFRESH=1 mise run vps:dotenv-mask [args]` | download a fresh copy, then run it |
| `mise run vps:dotenv-mask:refresh` | download a fresh copy only |

An entry with `default_args` always passes those flags, followed by any you
type, and gets one more task that passes only what you type:

| Command | Effect |
| --- | --- |
| `mise run vps:remnaconf` | `-r -q`: secrets redacted, only the JSON |
| `mise run vps:remnaconf -o config.json` | `-r -q -o config.json` |
| `mise run vps:remnaconf:custom [args]` | no default flags: **unredacted** unless you pass `-r` |

Arguments, stdin and the current directory pass through to the script
(`raw=true`, `dir="{{cwd}}"`), so `mise run vps:dotenv-mask -f .env.prod`
behaves like `curl … | bash -s -- -f .env.prod`. Use `mise run vps:dotenv-mask -- --help`
for the script's help, since mise takes a bare `--help` itself.

The cache lives in `${XDG_CACHE_HOME:-~/.cache}/mise-remote-scripts/<namespace>-<name>/`.
Downloads go to a temp file and replace the cached copy only when non-empty
and `bash -n` clean. When a scheduled refresh fails, the expired copy still
runs with a warning and the next run retries. A forced refresh, a first
download or a changed `url` fail instead.

The namespace directory belongs to the role: with `configure_mise_prune`
(default on) entries listed in neither `configure_mise_remote_scripts` nor
`configure_mise_local_scripts` are removed.

```yaml
configure_mise_remote_scripts:
  - name: dotenv-mask            # [A-Za-z0-9_-]
    description: Mask sensitive values in a dotenv file
    url: https://gist.github.com/<user>/<id>/raw/dotenv-mask-output.sh
    ttl_days: 7                  # optional, configure_mise_remote_scripts_ttl_days
    filename: script.sh          # optional, defaults to the URL basename
    default_args: ["-r", "-q"]   # optional, adds the <name>:custom task
```

## Local scripts

`configure_mise_local_scripts` lists scripts shipped with the role
(`templates/local/<src>`), deployed as a single file task
`<namespace>:<name>`. They download nothing. Names share the namespace with
the remote scripts and must not repeat one of them.

```yaml
configure_mise_local_scripts:
  - name: logs                   # [A-Za-z0-9_-], not "refresh"
    description: Browse ~/logs with fzf and follow the chosen log in a pager
    src: logs.sh.j2
```

### `vps:logs`

Picks a log under `configure_mise_logs_dir` (`~/logs`, or `LOGS_DIR`) and opens
it in a pager that follows new lines. Rotated and archived files
(`configure_mise_logs_rotated_regex`: `.1`, `.gz`, dateext, caddy's
`-<timestamp>-size.log`…) are hidden unless `-a` is given.

| Command | Effect |
| --- | --- |
| `mise run vps:logs` | fzf over every live log in the tree, newest first, with a tail preview |
| `mise run vps:logs common` | case-insensitive part of the path: one match opens it, several open fzf with just those |
| `mise run vps:logs -a access` | include rotated / compressed logs |
| `mise run vps:logs -F caddy/common` | open without following |
| `mise run vps:logs -p less nginx/error` | force a pager (also `LOGS_PAGER=less`) |
| `mise run vps:logs -l [query]` | print the matching absolute paths and exit |
| `mise run vps:logs -h` | help (`-- --help` works too; a bare `--help` is mise's) |

In fzf: `ctrl-a` shows all logs, `ctrl-o` live logs only, `ctrl-r` refreshes
the preview. The picker needs fzf and fails without it; a query with a single
match does not.

Pager order is `configure_mise_logs_pagers` (moor, bat, less), first installed wins:

| Pager | Live log | Compressed log / `-F` |
| --- | --- | --- |
| moor | `moor -follow`, stays at the end as lines arrive | `moor` (decompresses itself) |
| bat (`batcat`) | streams `tail -F` with highlighting, no paging; ctrl-c quits | decompressed into `bat --paging=always` |
| less | `less +F`: ctrl-c to scroll/search, `F` to follow again, `q` quits | decompressed into `less +G` |

Logs written by containers are usually `root:root 0600`: files the user cannot
read are opened through `sudo`. The password, if sudo needs one, is asked once
before fzf starts so the previews can use `sudo -n`.

### `vps:units`

Lists the systemd units this repository wrote on the host and acts on one.
Nothing is registered at deploy time. The task finds them when it runs: unit files
that carry `X-Managed-By=<configure_mise_units_marker>` (`ansible-my`) in
`[Unit]`, in `/etc/systemd/system` and in `~/.config/systemd/user` of the
current user and of every lingering account (`/var/lib/systemd/linger`). A
unit removed by its role therefore disappears from the list. A service and the
timer that starts it (`Unit=`, or the same name) are one entry.

The marker is written by `kwtoolset/systemd_timer` (`systemd_timer_marker`) for
all its callers, and directly in the units of the mongodb/postgres backups, the
Remnawave restart timer and egress units, and ufw-docker-automated. A new role
that writes units must add it too. Units written before the marker existed
show up only after their role ran again; `-A` lists them meanwhile through
their `Ansible managed` header.

| Command | Effect |
| --- | --- |
| `mise run vps:units` | fzf over all units, `systemctl status` as preview, then an action menu |
| `mise run vps:units -l [query]` | print the table: name, scope (`system` / `user:<account>`), state, last timer run, next run (`off` = timer stopped) |
| `mise run vps:units topgrade` | an exact name, or a part matching one unit, skips the picker |
| `mise run vps:units topgrade logs` | …and an action skips the menu |
| `mise run vps:units -y resticprofile-backup-home_user start` | mutating actions ask first unless `-y` (required without a terminal) |
| `mise run vps:units -A` | also units with only an `Ansible managed` header |

Actions: `status`, `logs` (journal at its end in the pager), `follow`,
`start` / `restart` (no waiting; then follows the journal: ctrl-c stops following,
not the unit), `stop`, `enable` / `disable` (`--now`, the timer when there is
one), `cat`. Pagers as for `vps:logs` (`-p`, `LOGS_PAGER`).

System units go through `sudo systemctl`. A user unit of another account goes through
`sudo -u <account> env XDG_RUNTIME_DIR=/run/user/<uid> systemctl --user`, which also
works where `--machine=<account>@` does not (systemd < 248). Its journal is read as
root with `_SYSTEMD_USER_UNIT=` / `USER_UNIT=` plus `_UID=`, because `--user-unit`
would match root's uid. The sudo password, if needed, is asked once up front.
