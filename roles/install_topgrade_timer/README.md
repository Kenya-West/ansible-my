# install_topgrade_timer

Installs a system-scope oneshot `topgrade.service` and `topgrade.timer`, daily
by default (randomized up to 2h, `Persistent=true`). The `topgrade` binary is
installed by deb-get: the role requires deb-get and `topgrade` in
`packages_deb_list`, and if topgrade is missing it installs it through the
`install_packages_deb` role (failing if that does not work). The service is
skipped (`ConditionPathExists`) if the binary is missing.

The service runs as `standard_user` (`topgrade_user`), not root, as topgrade
intends: system steps (apt, snap, deb-get, …) elevate with passwordless `sudo`,
per-user steps (cargo, mise, …) update that user's tools. It stays a system
unit (`User=`), so it keeps its ordering against `apt-daily*` /
`unattended-upgrades*` (the dpkg lock); a `systemctl --user` unit could not.

Runs `topgrade --config /etc/topgrade/topgrade.toml --yes --no-ask-retry`
plus `--disable <step>` for each of `topgrade_disable_steps` (default:
`containers`; `uv`, which `install_uv_tools_timer` owns; `self_update`, since
deb-get updates topgrade). Flags are for topgrade >= 18, which renamed
`--no-retry` and turned `--no-self-update` into the `self_update` step. The
managed config pins `sudo_command = "sudo"` (topgrade would pick doas first)
and sets `apt_arguments` to `--force-confdef --force-confold`, so apt never
stops at a conffile prompt. `/etc/sudoers.d/topgrade` keeps `DEBIAN_FRONTEND`
(`noninteractive`, set in the unit) through sudo for the user.

Override via `topgrade_*` variables; `role_state: absent` removes the units and
the config.
