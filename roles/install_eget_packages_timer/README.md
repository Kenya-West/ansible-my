# install_eget_packages_timer

Installs a system-scope oneshot `eget-packages-upgrade.service` and
`eget-packages-upgrade.timer`. Every Sunday at 05:00 (randomized up to 2h,
`Persistent=true`) the service updates every package in `standard_user`'s eget
`installed.toml`, with the asset filters and pinned tags of `eget.toml`.

Requires inherelab's eget (`playbooks/base/eget.yaml`), the packages and their
config (`copy_binaries_to_hosts.yaml` or `packages_eget_inherelab.yaml`) and
`github_api_token_eget`. The role fails if any of them is missing.

The service runs `/usr/local/sbin/eget-packages-upgrade` instead of a bare
`eget update --all`, because that command:

- exits 0 when it could not check packages (expired token, rate limit, no
  network). The script fails the unit then, and names the packages;
- never updates packages installed from a plain URL (`rclone`, `ufw-docker`).
  The script downloads them again on every run.

It runs as root with the user's `HOME`, since `dnscrypt-proxy` goes to
`/usr/sbin`, then gives `/usr/local/bin` and eget's state back to the user, as
`install_packages_eget_inherelab` does.

## Good to know

- One failed package does not stop the others, but the unit ends as failed.
- Services are not restarted. A running program (`dnscrypt-proxy`,
  `ufw-docker-automated`) keeps its old version until its next restart; eget
  leaves the old file as `<name>.old` until the next update.
- To hold a package back, set `tag` for it in `packages_binary_list` and deploy
  the list again.
- eget updates itself only once it is listed in `installed.toml`: on a new host,
  after the second run of `playbooks/base/eget.yaml`. A release pinned for CPUs
  without AVX stays pinned.
- The GitHub token is stored on the host in `/etc/eget-packages-upgrade.env`
  (root, 0600). Use one without any permissions: it only raises the rate limit.
  After changing it, run the playbook again.

Run it now with `systemctl start eget-packages-upgrade`; the log is in
`journalctl -u eget-packages-upgrade`.

Override via `eget_timer_*` variables; `role_state: absent` removes the units,
the script and the token file.
