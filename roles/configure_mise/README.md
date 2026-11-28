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
(default on) task directories not listed are removed.

```yaml
configure_mise_remote_scripts:
  - name: dotenv-mask            # [A-Za-z0-9_-]
    description: Mask sensitive values in a dotenv file
    url: https://gist.github.com/<user>/<id>/raw/dotenv-mask-output.sh
    ttl_days: 7                  # optional, configure_mise_remote_scripts_ttl_days
    filename: script.sh          # optional, defaults to the URL basename
```
